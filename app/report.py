from __future__ import annotations

import json
from typing import Any

from app.llm import ModelRouter
from app.logging_utils import append_trace


def write_report(state: dict[str, Any], router: ModelRouter) -> str:
    if _should_use_remote_writer(state):
        try:
            return _remote_write_report(state, router)
        except Exception as exc:  # noqa: BLE001
            append_trace(state, "writer.remote_fallback", {"reason": str(exc)})
    return _local_write_report(state)


def _should_use_remote_writer(state: dict[str, Any]) -> bool:
    return not (state.get("inject_hallucination") and state.get("review_iteration", 0) == 0)


def _remote_write_report(state: dict[str, Any], router: ModelRouter) -> str:
    messages = [
        {
            "role": "system",
            "content": (
                "You are a biomedical target assessment writer. Write a concise Chinese target "
                "triage report. Use only the Evidence Ledger and the druggability assessment. "
                "Every key claim must cite evidence_id when possible. If evidence is weak, indirect, "
                "or unverified, state the limitation explicitly."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "task": state["task"],
                    "evidence_ledger": state.get("evidence", []),
                    "druggability_assessment": state.get("druggability_assessment", {}),
                    "review_feedback": state.get("review", {}),
                    "iteration": state.get("review_iteration", 0),
                },
                ensure_ascii=False,
            ),
        },
    ]
    response = router.chat("writer", messages, temperature=1.0)
    append_trace(state, "writer.remote_report", {"model": response.model})
    return response.text


def _local_write_report(state: dict[str, Any]) -> str:
    gene = state.get("gene_symbol", "TP53")
    disease = state.get("disease_area", "cardiovascular disease")
    evidence = state.get("evidence", [])
    review_iteration = state.get("review_iteration", 0)
    inject = state.get("inject_hallucination") and review_iteration == 0

    gwas = _first_payload(evidence, "querygwasdata")
    expr = _first_payload(evidence, "query_expression_atlas")
    lit = _first_payload(evidence, "search_pubmed_literature")
    verification = [
        item
        for item in evidence
        if item.get("tool_name") == "verify_literature_reference" and item.get("payload", {}).get("verified")
    ]
    druggability = state.get("druggability_assessment", {})

    cvd_assoc = _find_association(gwas, disease)
    heart_expr = _find_expression(expr, "heart")
    articles = lit.get("articles", []) if lit else []

    heart_level = "high" if inject else (heart_expr or {}).get("expression_level", "unknown")
    hallucination_note = " DEMO_INJECTION: this intentionally contradicts the expression evidence." if inject else ""

    lines = [
        f"# Target Triage Report: {gene} / {disease}",
        "",
        "## 1. Executive Summary",
        _recommendation(gene, cvd_assoc, heart_expr),
        "",
        "## 2. Genetic Evidence",
    ]
    if cvd_assoc:
        lines.append(
            "- Mock GWAS evidence links "
            f"{gene} to {cvd_assoc.get('phenotype')} with evidence_strength="
            f"{cvd_assoc.get('evidence_strength')}, p_value={cvd_assoc.get('p_value')}, "
            f"odds_ratio={cvd_assoc.get('odds_ratio')}. Interpretation: "
            f"{cvd_assoc.get('interpretation')} [{cvd_assoc.get('evidence_id')}]"
        )
    else:
        lines.append("- No direct disease-association evidence was found in the mock ledger.")

    lines.extend(["", "## 3. Expression And Safety"])
    if heart_expr:
        lines.append(
            f"- Cardiac expression is reported as {heart_level}, TPM={heart_expr.get('expression_tpm')}."
            f"{hallucination_note} Safety note: {heart_expr.get('safety_note')} "
            f"[{heart_expr.get('evidence_id')}]"
        )
    if expr:
        for profile in expr.get("expression_profiles", []):
            if profile.get("tissue") != "heart":
                lines.append(
                    f"- {profile.get('tissue')}: expression_level={profile.get('expression_level')}, "
                    f"TPM={profile.get('expression_tpm')}. {profile.get('safety_note')} "
                    f"[{profile.get('evidence_id')}]"
                )

    lines.extend(["", "## 4. Literature And Reference Verification"])
    if articles:
        for article in articles[:3]:
            verify_note = _verification_note(article, verification)
            lines.append(
                f"- {article.get('title')} ({article.get('journal')}, {article.get('year')}, "
                f"PMID:{article.get('pmid')}) says: {article.get('abstract')} "
                f"support_type={article.get('claim_support')}. {verify_note} "
                f"[{article.get('evidence_id')}]"
            )
    else:
        lines.append("- No literature snippets were found.")

    lines.extend(["", "## 5. GPT-5.5 Druggability And Natural Protein Existence Inference"])
    if druggability:
        lines.append(
            "- Protein natural-existence probability: "
            f"{druggability.get('protein_natural_existence_probability')} "
            f"({druggability.get('probability_label')}); "
            f"model={druggability.get('model')}; "
            f"used_remote_model={druggability.get('used_remote_model')}; "
            f"candidate_sequence_length={druggability.get('candidate_protein_sequence_length')}."
        )
        lines.append(f"- Natural-existence rationale: {druggability.get('natural_existence_rationale')}")
        lines.append(
            f"- Druggability score: {druggability.get('druggability_score_0_to_100')}/100. "
            f"{druggability.get('druggability_rationale')}"
        )
        risks = druggability.get("key_risks", [])
        if risks:
            lines.append("- Key risks: " + "; ".join(str(risk) for risk in risks))
    else:
        lines.append("- Druggability inference was not available.")

    lines.extend(
        [
            "",
            "## 6. Initial Go/No-Go Logic",
            _druggability_judgement(gene, disease, cvd_assoc, druggability),
            "",
            "## 7. Next Checks",
            "- Replace mock GWAS with GWAS Catalog / Open Targets association evidence.",
            "- Verify target protein sequence and isoforms with UniProt / Ensembl.",
            "- Validate tissue and cell-type expression using GTEx or single-cell datasets.",
            "- Require all final references to pass PMID/DOI verification.",
        ]
    )
    append_trace(
        state,
        "writer.local_report",
        {"iteration": review_iteration, "inject_hallucination": bool(inject)},
    )
    return "\n".join(lines)


def _first_payload(evidence: list[dict[str, Any]], tool_name: str) -> dict[str, Any]:
    for item in evidence:
        if item.get("tool_name") == tool_name and item.get("ok"):
            return item.get("payload", {})
    return {}


def _find_association(gwas_payload: dict[str, Any], disease_area: str) -> dict[str, Any] | None:
    disease_area = disease_area.lower()
    for item in gwas_payload.get("associations", []):
        if disease_area in item.get("disease_area", "").lower():
            return item
    return gwas_payload.get("associations", [None])[0]


def _find_expression(expr_payload: dict[str, Any], tissue: str) -> dict[str, Any] | None:
    for item in expr_payload.get("expression_profiles", []):
        if tissue.lower() in item.get("tissue", "").lower():
            return item
    return None


def _recommendation(gene: str, assoc: dict[str, Any] | None, heart_expr: dict[str, Any] | None) -> str:
    strength = (assoc or {}).get("evidence_strength", "unknown")
    heart_level = (heart_expr or {}).get("expression_level", "unknown")
    if strength == "strong":
        return (
            f"- {gene} has strong mock human genetic support and can be treated as a higher-priority "
            f"target for deeper validation. Genetic evidence strength={strength}; cardiac expression={heart_level}."
        )
    if gene.upper() == "TP53":
        return (
            f"- {gene} has biological plausibility for cardiovascular biology, but current evidence supports "
            "cautious mechanism exploration rather than direct first-line target advancement. "
            f"Genetic evidence strength={strength}; cardiac expression={heart_level}; systemic p53 modulation "
            "has likely safety-window concerns."
        )
    return (
        f"- {gene} has incomplete evidence for direct target advancement. Genetic evidence strength={strength}; "
        f"cardiac expression={heart_level}."
    )


def _druggability_judgement(
    gene: str,
    disease: str,
    assoc: dict[str, Any] | None,
    druggability: dict[str, Any],
) -> str:
    strength = (assoc or {}).get("evidence_strength", "unknown")
    score = druggability.get("druggability_score_0_to_100")
    if gene.upper() == "TP53":
        return (
            f"- For {gene} as a {disease} target, the initial decision is cautious/no-go for direct "
            "systemic target advancement. The major issue is not whether TP53 exists as a natural protein, "
            "but whether the p53 pathway can be modulated safely in a cardiovascular indication. "
            f"GPT-based druggability score={score}; mock genetic evidence={strength}."
        )
    if strength == "strong":
        return (
            f"- For {gene} as a {disease} target, the initial decision is go-for-validation. "
            f"GPT-based druggability score={score}; mock genetic evidence={strength}. Real database "
            "confirmation is still required before any production conclusion."
        )
    return (
        f"- For {gene} as a {disease} target, the initial decision is exploratory. "
        f"GPT-based druggability score={score}; mock genetic evidence={strength}."
    )


def _verification_note(article: dict[str, Any], verification: list[dict[str, Any]]) -> str:
    pmid = article.get("pmid")
    doi = article.get("doi")
    for item in verification:
        payload = item.get("payload", {})
        identifier = payload.get("identifier")
        metadata = payload.get("metadata", {})
        if identifier in {pmid, doi} or metadata.get("pmid") == pmid or metadata.get("doi") == doi:
            return f"Reference verified by {payload.get('source')}."
    return "Reference has not passed live PMID/DOI verification."
