from __future__ import annotations

import json
import re
from typing import Any

from app.llm import ModelRouter, parse_json_object
from app.logging_utils import append_trace


def review_report(state: dict[str, Any], router: ModelRouter) -> dict[str, Any]:
    issues = _programmatic_checks(state)
    llm_review = _remote_reviewer_check(state, router)
    if llm_review:
        issues.extend(_normalize_llm_issues(llm_review.get("issues", [])))

    deduped = _dedupe_issues(issues)
    blocking = [issue for issue in deduped if issue.get("severity") in {"high", "medium"}]
    passed = not blocking
    review = {
        "passed": passed,
        "decision": "pass" if passed else "revise",
        "reviewer_model": router.model_for_role("reviewer"),
        "used_remote_reviewer": bool(llm_review),
        "issues": deduped,
        "summary": (
            "Reviewer approved the report against the Evidence Ledger."
            if passed
            else f"Reviewer found {len(blocking)} blocking issue(s) requiring revision."
        ),
    }
    append_trace(
        state,
        "reviewer.result",
        {
            "model": review["reviewer_model"],
            "used_remote_reviewer": review["used_remote_reviewer"],
            "passed": passed,
            "issue_count": len(deduped),
        },
    )
    return review


def _remote_reviewer_check(state: dict[str, Any], router: ModelRouter) -> dict[str, Any] | None:
    messages = [
        {
            "role": "system",
            "content": (
                "You are the Reviewer Agent for a biomedical AI Scientist workflow. Use strict "
                "claim-evidence alignment. The draft report may contain hallucinations. Compare it "
                "against the Evidence Ledger and the druggability assessment only. Return JSON object "
                "with fields: passed, issues, summary. Each issue must include type, severity, claim, "
                "evidence_id, evidence, suggested_fix. Do not introduce external facts."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "task": state["task"],
                    "draft_report": state.get("draft_report", ""),
                    "evidence_ledger": state.get("evidence", []),
                    "druggability_assessment": state.get("druggability_assessment", {}),
                    "previous_review": state.get("review", {}),
                },
                ensure_ascii=False,
            ),
        },
    ]
    try:
        response = router.chat("reviewer", messages, temperature=1.0)
        parsed = parse_json_object(response.text)
        append_trace(
            state,
            "reviewer.remote_check",
            {"model": response.model, "parsed": parsed},
        )
        return parsed
    except Exception as exc:  # noqa: BLE001
        append_trace(
            state,
            "reviewer.remote_fallback",
            {
                "model": router.model_for_role("reviewer"),
                "reason": str(exc),
                "fallback": "programmatic_claim_evidence_checks",
            },
        )
        return None


def _programmatic_checks(state: dict[str, Any]) -> list[dict[str, Any]]:
    report = state.get("draft_report", "")
    evidence = state.get("evidence", [])
    issues: list[dict[str, Any]] = []

    heart = _heart_expression(evidence)
    if heart:
        heart_level = heart.get("expression_level")
        if _has_positive_heart_high_expression_claim(report) and heart_level not in {"high", "very_high"}:
            issues.append(
                {
                    "type": "data_mismatch",
                    "severity": "high",
                    "claim": "Report claims high cardiac expression.",
                    "evidence_id": heart.get("evidence_id"),
                    "evidence": f"Expression atlas returned heart expression_level={heart_level}, TPM={heart.get('expression_tpm')}.",
                    "suggested_fix": "Revise cardiac expression to match the expression atlas evidence.",
                }
            )

    cvd_assoc = _cardiovascular_association(evidence)
    if cvd_assoc:
        p_value = float(cvd_assoc.get("p_value", 1.0))
        strength = cvd_assoc.get("evidence_strength")
        if _has_positive_strong_genetic_claim(report) and (p_value > 5e-8 or strength != "strong"):
            issues.append(
                {
                    "type": "overstatement",
                    "severity": "medium",
                    "claim": "Report overstates cardiovascular genetic validation.",
                    "evidence_id": cvd_assoc.get("evidence_id"),
                    "evidence": f"GWAS evidence is strength={strength}, p_value={p_value}.",
                    "suggested_fix": "Describe the genetic evidence as suggestive/moderate rather than strong causal validation.",
                }
            )

    if state.get("enable_literature_verification"):
        issues.extend(_reference_verification_checks(evidence))

    cited_ids = set(re.findall(r"\[(gwas_[^\]]+|expr_[^\]]+|lit_[^\]]+)\]", report))
    known_ids = set(_iter_evidence_ids(evidence))
    missing = sorted(cited_ids - known_ids)
    if missing:
        issues.append(
            {
                "type": "citation_not_in_ledger",
                "severity": "high",
                "claim": f"Report cites evidence ids not present in ledger: {missing}",
                "evidence_id": "evidence_ledger",
                "evidence": f"Known ids: {sorted(known_ids)}",
                "suggested_fix": "Remove or replace unsupported evidence citations.",
            }
        )
    return issues


def _reference_verification_checks(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    articles: list[dict[str, Any]] = []
    for item in evidence:
        if item.get("tool_name") == "search_pubmed_literature" and item.get("ok"):
            articles.extend(item.get("payload", {}).get("articles", []))
    if not articles:
        return issues

    verified_pairs: set[tuple[str | None, str | None]] = set()
    verification_failures: list[str] = []
    for item in evidence:
        if item.get("tool_name") != "verify_literature_reference":
            continue
        payload = item.get("payload", {})
        metadata = payload.get("metadata", {})
        if payload.get("verified") is True:
            verified_pairs.add((metadata.get("pmid"), metadata.get("doi")))
            verified_pairs.add((payload.get("identifier"), payload.get("identifier")))
        else:
            verification_failures.append(str(payload.get("identifier") or item.get("arguments", {}).get("identifier")))

    for article in articles[:3]:
        pmid = article.get("pmid")
        doi = article.get("doi")
        verified = (pmid, doi) in verified_pairs or (pmid, pmid) in verified_pairs or (doi, doi) in verified_pairs
        if not verified:
            issues.append(
                {
                    "type": "unverified_reference",
                    "severity": "medium",
                    "claim": f"Literature reference has not passed live verification: PMID={pmid}, DOI={doi}",
                    "evidence_id": article.get("evidence_id", "literature_reference"),
                    "evidence": f"Verification failures: {verification_failures}",
                    "suggested_fix": "Do not treat this reference as grounded until PMID/DOI verification succeeds.",
                }
            )
    return issues


def _has_positive_strong_genetic_claim(report: str) -> bool:
    lowered = report.lower()
    negatives = (
        "not strong causal",
        "not strong genetic",
        "not direct causal",
        "\u4e0d\u662f\u5f3a\u56e0\u679c",
        "\u4e0d\u652f\u6301\u5f3a\u56e0\u679c",
        "\u4e0d\u662f\u5f3a\u9057\u4f20",
    )
    if any(pattern in lowered or pattern in report for pattern in negatives):
        return False
    positives = (
        "strong causal",
        "strong genetic validation",
        "\u5f3a\u56e0\u679c",
        "\u5f3a\u9057\u4f20\u8bc1\u636e",
        "\u5f3a\u9057\u4f20\u9a8c\u8bc1",
    )
    return any(pattern in lowered or pattern in report for pattern in positives)


def _has_positive_heart_high_expression_claim(report: str) -> bool:
    lowered = report.lower()
    negatives = (
        "no high cardiac expression",
        "not highly expressed in heart",
        "does not indicate direct high cardiac expression",
        "\u672a\u63d0\u793a\u5fc3\u810f\u9ad8\u8868\u8fbe",
        "\u4e0d\u662f\u5fc3\u810f\u9ad8\u8868\u8fbe",
    )
    if any(pattern in lowered or pattern in report for pattern in negatives):
        return False
    positives = (
        "cardiac expression is reported as high",
        "high cardiac expression",
        "highly expressed in heart",
        "\u5fc3\u810f\u7ec4\u7ec7\u4e3a\u9ad8\u8868\u8fbe",
        "\u5fc3\u810f\u9ad8\u8868\u8fbe",
    )
    return any(pattern in lowered or pattern in report for pattern in positives)


def _normalize_llm_issues(raw_issues: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_issues, list):
        return []
    normalized = []
    for issue in raw_issues:
        if not isinstance(issue, dict):
            continue
        normalized.append(
            {
                "type": str(issue.get("type", "llm_review_issue")),
                "severity": str(issue.get("severity", "medium")).lower(),
                "claim": str(issue.get("claim", "")),
                "evidence_id": str(issue.get("evidence_id", "")),
                "evidence": str(issue.get("evidence", "")),
                "suggested_fix": str(issue.get("suggested_fix", "")),
            }
        )
    return normalized


def _dedupe_issues(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str]] = set()
    deduped: list[dict[str, Any]] = []
    for issue in issues:
        key = (issue.get("type", ""), issue.get("evidence_id", ""), issue.get("claim", ""))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(issue)
    return deduped


def _heart_expression(evidence: list[dict[str, Any]]) -> dict[str, Any] | None:
    for item in evidence:
        if item.get("tool_name") != "query_expression_atlas" or not item.get("ok"):
            continue
        for profile in item.get("payload", {}).get("expression_profiles", []):
            if "heart" in profile.get("tissue", "").lower():
                return profile
    return None


def _cardiovascular_association(evidence: list[dict[str, Any]]) -> dict[str, Any] | None:
    for item in evidence:
        if item.get("tool_name") != "querygwasdata" or not item.get("ok"):
            continue
        for assoc in item.get("payload", {}).get("associations", []):
            if "cardiovascular" in assoc.get("disease_area", "").lower():
                return assoc
    return None


def _iter_evidence_ids(evidence: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for item in evidence:
        payload = item.get("payload", {})
        if isinstance(payload, dict):
            for value in _walk_dicts(payload):
                evidence_id = value.get("evidence_id")
                if evidence_id:
                    ids.append(evidence_id)
    return ids


def _walk_dicts(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        found.append(value)
        for child in value.values():
            found.extend(_walk_dicts(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_walk_dicts(child))
    return found

