from __future__ import annotations

import json
from typing import Any


def to_pretty_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)


def render_run_markdown(state: dict[str, Any]) -> str:
    sections = [
        f"# AI Scientist Run Log: {state.get('run_id')}",
        "",
        "## Task",
        state.get("task", ""),
        "",
        "## Status",
        f"- status: {state.get('status')}",
        f"- review_iteration: {state.get('review_iteration')}",
        f"- reviewer_passed: {state.get('review', {}).get('passed')}",
        "",
        "## Research Plan",
        "```json",
        to_pretty_json(state.get("research_plan", [])),
        "```",
        "",
        "## Tool Calls",
        "```json",
        to_pretty_json(state.get("tool_calls", [])),
        "```",
        "",
        "## Evidence Ledger",
        "```json",
        to_pretty_json(state.get("evidence", [])),
        "```",
        "",
        "## Druggability And Natural Protein Existence",
        "```json",
        to_pretty_json(state.get("druggability_assessment", {})),
        "```",
        "",
        "## Draft / Final Report",
        state.get("final_report") or state.get("draft_report", ""),
        "",
        "## Reviewer Result",
        "```json",
        to_pretty_json(state.get("review", {})),
        "```",
        "",
        "## Execution Trace",
        "```json",
        to_pretty_json(state.get("trace", [])),
        "```",
    ]
    return "\n".join(sections)


def render_console_summary(state: dict[str, Any], *, show_trace: bool = False) -> str:
    parts = [
        f"Run ID: {state.get('run_id')}",
        f"Status: {state.get('status')}",
        f"Reviewer: {state.get('review', {}).get('reviewer_model')} | passed={state.get('review', {}).get('passed')}",
        "",
        "Research plan:",
        to_pretty_json(state.get("research_plan", [])),
        "",
        "Tool calls:",
        to_pretty_json(state.get("tool_calls", [])),
        "",
        "Reviewer result:",
        to_pretty_json(state.get("review", {})),
        "",
        "Druggability assessment:",
        to_pretty_json(state.get("druggability_assessment", {})),
        "",
        "Final report:",
        state.get("final_report") or state.get("draft_report", ""),
    ]
    if show_trace:
        parts.extend(["", "Trace:", to_pretty_json(state.get("trace", []))])
    return "\n".join(parts)
