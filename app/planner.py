from __future__ import annotations

import json
import re
from typing import Any

from app.llm import LLMUnavailable, ModelRouter, parse_json_array
from app.logging_utils import append_trace
from app.tool_factory import ToolRegistry


GENE_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,9}\b")


class ResearchPlanner:
    def __init__(self, registry: ToolRegistry, router: ModelRouter) -> None:
        self.registry = registry
        self.router = router

    def plan(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            return self._remote_plan(state)
        except Exception as exc:  # noqa: BLE001 - local fallback keeps demo runnable.
            append_trace(
                state,
                "planner.remote_fallback",
                {"reason": str(exc), "fallback": "metadata_scored_local_planner"},
            )
            return self._local_plan(state)

    def _remote_plan(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        specs = self.registry.describe_for_agent()
        messages = [
            {
                "role": "system",
                "content": (
                    "You are the planning component of an AI Scientist target-evaluation agent. "
                    "Choose tool calls based on the user task and available tool specs. Do not assume "
                    "facts not available from tools. Return only JSON array. Each item must have "
                    "tool_name, arguments, and rationale. Prefer the required biomedical evidence tools "
                    "when the target assessment needs genetics, expression/safety, and literature evidence."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "task": state["task"],
                        "available_tools": specs,
                    },
                    ensure_ascii=False,
                ),
            },
        ]
        response = self.router.chat("planner", messages, temperature=0.0)
        tool_calls = parse_json_array(response.text)
        append_trace(
            state,
            "planner.remote_plan",
            {"model": response.model, "tool_calls": tool_calls},
        )
        return self._sanitize_plan(tool_calls, state)

    def _local_plan(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        task = state["task"]
        gene_symbol = extract_gene_symbol(task)
        disease_area = extract_disease_area(task)
        state["gene_symbol"] = gene_symbol
        state["disease_area"] = disease_area

        candidates = [
            {
                "tool_name": "querygwasdata",
                "arguments": {"genesymbol": gene_symbol},
                "rationale": "Assess human genetic support and disease association strength.",
                "score": score_tool(task, ("gwas", "genetic", "关联", "p-value", "遗传", "可行性")),
            },
            {
                "tool_name": "query_expression_atlas",
                "arguments": {"gene_symbol": gene_symbol},
                "rationale": "Assess tissue expression and on-target safety risk.",
                "score": score_tool(task, ("expression", "表达", "组织", "风险", "安全", "心脏")),
            },
            {
                "tool_name": "search_pubmed_literature",
                "arguments": {"query": f"{gene_symbol} {disease_area} target feasibility safety"},
                "rationale": "Retrieve literature snippets for mechanism and translational context.",
                "score": score_tool(task, ("literature", "pubmed", "文献", "机制", "论文", "可行性")),
            },
        ]
        candidates.sort(key=lambda item: (-item["score"], item["tool_name"]))
        tool_calls = [{k: v for k, v in item.items() if k != "score"} for item in candidates]
        append_trace(
            state,
            "planner.local_plan",
            {
                "gene_symbol": gene_symbol,
                "disease_area": disease_area,
                "tool_calls": tool_calls,
                "note": "Order is metadata-scored from task/tool descriptions, not a fixed if-else chain.",
            },
        )
        return tool_calls

    def _sanitize_plan(self, tool_calls: list[dict[str, Any]], state: dict[str, Any]) -> list[dict[str, Any]]:
        sanitized: list[dict[str, Any]] = []
        for call in tool_calls:
            tool_name = call.get("tool_name")
            if not tool_name:
                continue
            try:
                self.registry.get(tool_name)
            except KeyError:
                continue
            sanitized.append(
                {
                    "tool_name": tool_name,
                    "arguments": call.get("arguments", {}),
                    "rationale": call.get("rationale", "Planned by model."),
                }
            )
        if not sanitized:
            raise LLMUnavailable("Remote planner produced no valid registered tool calls.")

        task = state["task"]
        state.setdefault("gene_symbol", extract_gene_symbol(task))
        state.setdefault("disease_area", extract_disease_area(task))
        return sanitized


def extract_gene_symbol(task: str) -> str:
    matches = GENE_RE.findall(task)
    blocked = {"AI", "CLI", "API", "RAG", "GWAS", "DNA", "RNA"}
    for match in matches:
        if match not in blocked:
            return match
    return "TP53"


def extract_disease_area(task: str) -> str:
    lowered = task.lower()
    if any(term in task for term in ("心血管", "冠心病", "心脏", "动脉粥样硬化")):
        return "cardiovascular disease"
    if any(term in lowered for term in ("cardiovascular", "heart", "coronary")):
        return "cardiovascular disease"
    if any(term in task for term in ("肿瘤", "癌")) or "cancer" in lowered:
        return "oncology"
    return "unspecified disease"


def score_tool(task: str, terms: tuple[str, ...]) -> int:
    lowered = task.lower()
    score = 1
    for term in terms:
        if term.lower() in lowered or term in task:
            score += 2
    return score

