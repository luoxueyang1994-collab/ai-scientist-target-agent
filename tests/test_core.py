from __future__ import annotations

import unittest

from app.graph import TargetEvaluationWorkflow
from app.reviewer import review_report


class CoreWorkflowTests(unittest.TestCase):
    def test_tool_registry_contains_required_tools(self) -> None:
        workflow = TargetEvaluationWorkflow()
        names = {spec.name for spec in workflow.registry.list_specs()}
        self.assertIn("querygwasdata", names)
        self.assertIn("query_expression_atlas", names)
        self.assertIn("search_pubmed_literature", names)
        self.assertIn("verify_literature_reference", names)
        self.assertIn("search_crossref_literature", names)

    def test_reviewer_catches_cardiac_expression_mismatch(self) -> None:
        workflow = TargetEvaluationWorkflow()
        state = workflow.run(
            "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性",
            inject_hallucination=True,
            enable_literature_verification=False,
        )
        self.assertEqual(state["status"], "completed")
        self.assertTrue(state["review"]["passed"])
        self.assertIn("low_to_moderate", state["final_report"])
        trace_events = [item["event"] for item in state["trace"]]
        self.assertIn("workflow.review_failed_revise", trace_events)
        self.assertIn("workflow.prepare_revision", trace_events)


if __name__ == "__main__":
    unittest.main()
