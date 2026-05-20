from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.graph import TargetEvaluationWorkflow


app = FastAPI(title="AI Scientist Target Evidence Agent", version="1.0.0")
workflow = TargetEvaluationWorkflow()
RUNS: dict[str, dict[str, Any]] = {}


class EvaluateRequest(BaseModel):
    task: str
    inject_hallucination: bool = False
    enable_literature_verification: bool = True
    candidate_protein_sequence: str = ""


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "registered_tools": [spec.name for spec in workflow.registry.list_specs()],
        "reviewer_model": workflow.settings.reviewer_model,
        "druggability_model": workflow.settings.druggability_model,
    }


@app.post("/api/evaluate")
def evaluate(request: EvaluateRequest) -> dict[str, Any]:
    state = workflow.run(
        request.task,
        inject_hallucination=request.inject_hallucination,
        enable_literature_verification=request.enable_literature_verification,
        candidate_protein_sequence=request.candidate_protein_sequence,
    )
    RUNS[state["run_id"]] = dict(state)
    return dict(state)


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    return RUNS.get(run_id, {"error": "run_id not found"})


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (
        "<!doctype html><html><head><meta http-equiv='refresh' content='0; url=/static/index.html'>"
        "</head><body>Redirecting...</body></html>"
    )


app.mount("/static", StaticFiles(directory="static"), name="static")
