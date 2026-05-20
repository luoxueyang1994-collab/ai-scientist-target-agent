from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.graph import TargetEvaluationWorkflow
from app.rendering import render_console_summary, render_run_markdown


DEFAULT_TASK = "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Run the AI Scientist target evaluation workflow.")
    parser.add_argument("task", nargs="?", default=DEFAULT_TASK, help="Natural language target-evaluation task.")
    parser.add_argument("--show-trace", action="store_true", help="Print the full execution trace.")
    parser.add_argument(
        "--inject-hallucination",
        action="store_true",
        help="Inject one wrong cardiac-expression claim in the first draft to demonstrate reviewer loop.",
    )
    parser.add_argument(
        "--no-live-literature-verify",
        action="store_true",
        help="Skip live PMID/DOI verification calls for offline demos.",
    )
    parser.add_argument(
        "--save-log",
        default="",
        help="Write a markdown run log to this path, for example logs/sample_run_tp53.md.",
    )
    parser.add_argument(
        "--candidate-protein-sequence",
        default="",
        help="Optional AI-generated protein sequence for GPT-5.5 natural-existence probability assessment.",
    )
    args = parser.parse_args()

    workflow = TargetEvaluationWorkflow()
    state = workflow.run(
        args.task,
        inject_hallucination=args.inject_hallucination,
        enable_literature_verification=not args.no_live_literature_verify,
        candidate_protein_sequence=args.candidate_protein_sequence,
    )
    print(render_console_summary(state, show_trace=args.show_trace))

    if args.save_log:
        path = Path(args.save_log)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_run_markdown(state), encoding="utf-8")
        print(f"\nSaved markdown run log: {path}")


if __name__ == "__main__":
    main()
