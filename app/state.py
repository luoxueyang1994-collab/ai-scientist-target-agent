from __future__ import annotations

from typing import Any, TypedDict


class TargetState(TypedDict, total=False):
    run_id: str
    task: str
    status: str
    gene_symbol: str
    disease_area: str
    candidate_protein_sequence: str
    research_plan: list[dict[str, Any]]
    tool_calls: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    draft_report: str
    final_report: str
    review: dict[str, Any]
    review_iteration: int
    max_review_loops: int
    inject_hallucination: bool
    enable_literature_verification: bool
    druggability_assessment: dict[str, Any]
    trace: list[dict[str, Any]]
