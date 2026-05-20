from __future__ import annotations

import uuid
from typing import Any

from app import literature_verify  # noqa: F401 - registers verify_literature_reference tool.
from app.config import Settings, load_settings
from app.druggability import infer_druggability_and_natural_existence
from app.llm import ModelRouter
from app.logging_utils import append_trace
from app.planner import ResearchPlanner
from app.report import write_report
from app.reviewer import review_report
from app.state import TargetState
from app.tool_factory import ToolExecutor
from app.tools import build_default_registry

try:
    from langgraph.graph import END, StateGraph
except Exception:  # noqa: BLE001 - LangGraph is optional for local smoke runs.
    END = "__end__"
    StateGraph = None


class TargetEvaluationWorkflow:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or load_settings()
        self.registry = build_default_registry()
        self.executor = ToolExecutor(self.registry)
        self.router = ModelRouter(self.settings)
        self.planner = ResearchPlanner(self.registry, self.router)
        self._compiled_graph = self._compile_langgraph()

    def run(
        self,
        task: str,
        *,
        inject_hallucination: bool | None = None,
        enable_literature_verification: bool | None = None,
        candidate_protein_sequence: str = "",
    ) -> TargetState:
        state: TargetState = {
            "run_id": f"run_{uuid.uuid4().hex[:10]}",
            "task": task,
            "status": "initialized",
            "research_plan": [],
            "tool_calls": [],
            "evidence": [],
            "candidate_protein_sequence": candidate_protein_sequence,
            "review_iteration": 0,
            "max_review_loops": self.settings.max_review_loops,
            "inject_hallucination": (
                self.settings.enable_hallucination_demo
                if inject_hallucination is None
                else inject_hallucination
            ),
            "enable_literature_verification": (
                self.settings.enable_literature_verification
                if enable_literature_verification is None
                else enable_literature_verification
            ),
            "druggability_assessment": {},
            "trace": [],
        }
        append_trace(
            state,
            "workflow.start",
            {
                "run_id": state["run_id"],
                "planner_model": self.settings.planner_model,
                "writer_model": self.settings.writer_model,
                "reviewer_model": self.settings.reviewer_model,
                "druggability_model": self.settings.druggability_model,
                "langgraph_available": self._compiled_graph is not None,
            },
        )
        if self._compiled_graph is not None:
            result = self._compiled_graph.invoke(state)
            return result
        return self._run_without_langgraph(state)

    def _compile_langgraph(self) -> Any:
        if StateGraph is None:
            return None
        workflow = StateGraph(TargetState)
        workflow.add_node("research", self.research_node)
        workflow.add_node("druggability_inference", self.druggability_inference_node)
        workflow.add_node("write_report", self.write_report_node)
        workflow.add_node("review", self.review_node)
        workflow.add_node("prepare_revision", self.prepare_revision_node)
        workflow.add_node("finalize", self.finalize_node)
        workflow.set_entry_point("research")
        workflow.add_edge("research", "druggability_inference")
        workflow.add_edge("druggability_inference", "write_report")
        workflow.add_edge("write_report", "review")
        workflow.add_conditional_edges(
            "review",
            self.route_after_review,
            {
                "revise": "prepare_revision",
                "finalize": "finalize",
            },
        )
        workflow.add_edge("prepare_revision", "write_report")
        workflow.add_edge("finalize", END)
        return workflow.compile()

    def _run_without_langgraph(self, state: TargetState) -> TargetState:
        append_trace(state, "workflow.langgraph_fallback", {"reason": "langgraph package unavailable"})
        state = self.research_node(state)
        state = self.druggability_inference_node(state)
        while True:
            state = self.write_report_node(state)
            state = self.review_node(state)
            route = self.route_after_review(state)
            if route == "finalize":
                return self.finalize_node(state)
            state = self.prepare_revision_node(state)

    def research_node(self, state: TargetState) -> TargetState:
        state["status"] = "researching"
        plan = self.planner.plan(state)
        state["research_plan"] = plan
        append_trace(state, "research.plan_ready", {"tool_count": len(plan), "plan": plan})
        for call in plan:
            execution = self.executor.execute(call["tool_name"], call.get("arguments", {}))
            self._record_tool_execution(state, execution.to_dict(), call.get("rationale", ""))

        if state.get("enable_literature_verification", self.settings.enable_literature_verification):
            self._verify_literature_from_evidence(state)
        return state

    def druggability_inference_node(self, state: TargetState) -> TargetState:
        state["status"] = "inferring_druggability"
        state["druggability_assessment"] = infer_druggability_and_natural_existence(state, self.router)
        return state

    def write_report_node(self, state: TargetState) -> TargetState:
        state["status"] = "writing_report"
        state["draft_report"] = write_report(state, self.router)
        append_trace(
            state,
            "workflow.draft_report_ready",
            {"iteration": state.get("review_iteration", 0), "chars": len(state.get("draft_report", ""))},
        )
        return state

    def review_node(self, state: TargetState) -> TargetState:
        state["status"] = "reviewing"
        state["review"] = review_report(state, self.router)
        return state

    def prepare_revision_node(self, state: TargetState) -> TargetState:
        iteration = state.get("review_iteration", 0)
        state["review_iteration"] = iteration + 1
        state["status"] = "preparing_revision"
        append_trace(
            state,
            "workflow.prepare_revision",
            {"from_iteration": iteration, "to_iteration": state["review_iteration"]},
        )
        return state

    def route_after_review(self, state: TargetState) -> str:
        review = state.get("review", {})
        if review.get("passed"):
            append_trace(state, "workflow.review_passed", {"iteration": state.get("review_iteration", 0)})
            return "finalize"

        iteration = state.get("review_iteration", 0)
        if iteration >= state.get("max_review_loops", self.settings.max_review_loops):
            append_trace(
                state,
                "workflow.review_limit_reached",
                {"iteration": iteration, "max_review_loops": state.get("max_review_loops")},
            )
            return "finalize"

        append_trace(
            state,
            "workflow.review_failed_revise",
            {"iteration": iteration, "issues": review.get("issues", [])},
        )
        return "revise"

    def finalize_node(self, state: TargetState) -> TargetState:
        review = state.get("review", {})
        state["status"] = "completed" if review.get("passed") else "needs_human_review"
        state["final_report"] = state.get("draft_report", "")
        append_trace(
            state,
            "workflow.finalized",
            {"status": state["status"], "review_passed": review.get("passed", False)},
        )
        return state

    def _record_tool_execution(self, state: TargetState, execution: dict[str, Any], rationale: str) -> None:
        execution["rationale"] = rationale
        state.setdefault("tool_calls", []).append(execution)
        state.setdefault("evidence", []).append(
            {
                "call_id": execution["call_id"],
                "tool_name": execution["tool_name"],
                "arguments": execution["arguments"],
                "ok": execution["ok"],
                "payload": execution.get("result") or {},
                "error": execution.get("error"),
                "latency_ms": execution.get("latency_ms"),
                "rationale": rationale,
            }
        )
        append_trace(
            state,
            "tool.executed",
            {
                "tool_name": execution["tool_name"],
                "arguments": execution["arguments"],
                "ok": execution["ok"],
                "latency_ms": execution["latency_ms"],
                "error": execution.get("error"),
            },
        )

    def _verify_literature_from_evidence(self, state: TargetState) -> None:
        articles: list[dict[str, Any]] = []
        for item in state.get("evidence", []):
            if item.get("tool_name") == "search_pubmed_literature" and item.get("ok"):
                articles.extend(item.get("payload", {}).get("articles", []))
        for article in articles[:3]:
            identifier = article.get("doi") or article.get("pmid") or article.get("title")
            if not identifier:
                continue
            execution = self.executor.execute(
                "verify_literature_reference",
                {
                    "identifier": str(identifier),
                    "expected_title": article.get("title", ""),
                },
            )
            self._record_tool_execution(
                state,
                execution.to_dict(),
                "Evidence-hardening policy: verify PMID/DOI returned by literature search.",
            )
