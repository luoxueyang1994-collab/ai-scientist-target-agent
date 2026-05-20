from __future__ import annotations

import json
from typing import Any

from app.llm import ModelRouter, parse_json_object
from app.logging_utils import append_trace


def infer_druggability_and_natural_existence(state: dict[str, Any], router: ModelRouter) -> dict[str, Any]:
    try:
        result = _remote_inference(state, router)
        append_trace(
            state,
            "druggability.remote_inference",
            {
                "model": router.model_for_role("druggability"),
                "protein_natural_existence_probability": result.get("protein_natural_existence_probability"),
            },
        )
        return result
    except Exception as exc:  # noqa: BLE001 - demo must still run without the external model.
        append_trace(
            state,
            "druggability.remote_fallback",
            {
                "model": router.model_for_role("druggability"),
                "reason": str(exc),
                "fallback": "evidence_ledger_rule_based_inference",
            },
        )
        return _local_inference(state, router.model_for_role("druggability"))


def _remote_inference(state: dict[str, Any], router: ModelRouter) -> dict[str, Any]:
    messages = [
        {
            "role": "system",
            "content": (
                "You are a senior AI Scientist reviewer for target druggability. "
                "Use the Evidence Ledger only. Estimate whether the target protein described by the "
                "gene symbol is likely to be a real naturally occurring protein, and reason about "
                "target druggability in the given disease context. Return only JSON with fields: "
                "model_role, target_gene, protein_natural_existence_probability, probability_label, "
                "natural_existence_rationale, druggability_score_0_to_100, druggability_rationale, "
                "key_risks, recommended_next_checks. Do not invent sequences or external citations."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "task": state.get("task", ""),
                    "target_gene": state.get("gene_symbol", ""),
                    "disease_area": state.get("disease_area", ""),
                    "candidate_protein_sequence": state.get("candidate_protein_sequence", ""),
                    "evidence_ledger": state.get("evidence", []),
                },
                ensure_ascii=False,
            ),
        },
    ]
    response = router.chat("druggability", messages, temperature=1.0)
    parsed = parse_json_object(response.text)
    parsed.setdefault("model_role", "druggability")
    parsed.setdefault("model", response.model)
    parsed["used_remote_model"] = True
    return parsed


def _local_inference(state: dict[str, Any], model: str) -> dict[str, Any]:
    gene = state.get("gene_symbol", "unknown")
    disease = state.get("disease_area", "unspecified disease")
    candidate_sequence = state.get("candidate_protein_sequence", "").strip().upper()
    gwas_strength = _gwas_strength(state.get("evidence", []), disease)
    heart_expression = _heart_expression_level(state.get("evidence", []))
    verified_refs = _verified_reference_count(state.get("evidence", []))

    is_known_target = gene.upper() in {"TP53", "PCSK9"}
    sequence_quality = _protein_sequence_quality(candidate_sequence)
    probability = 0.99 if is_known_target and not candidate_sequence else sequence_quality["natural_probability"]
    if verified_refs > 0:
        probability = max(probability, 0.98 if not candidate_sequence else probability)

    if gene.upper() == "TP53":
        score = 38
        rationale = (
            "TP53 is a real natural protein, but systemic modulation in cardiovascular disease "
            "has a narrow therapeutic window because p53 is a core tumor-suppressor and stress-response pathway."
        )
        risks = [
            "oncology safety liability",
            "stress-induced cardiomyocyte apoptosis/remodeling biology",
            "moderate rather than strong cardiovascular genetic support",
        ]
    elif gwas_strength == "strong":
        score = 82
        rationale = (
            f"{gene} has strong mock human genetic support and expression evidence does not indicate "
            "direct high cardiac expression risk in this demo."
        )
        risks = ["requires real database confirmation", "long-term safety and mechanism validation still needed"]
    else:
        score = 50
        rationale = (
            f"{gene} appears plausible as a natural protein only if supported by database evidence; "
            "current target druggability evidence is incomplete."
        )
        risks = ["weak evidence package", "entity normalization required"]

    return {
        "model_role": "druggability",
        "model": model,
        "used_remote_model": False,
        "target_gene": gene,
        "disease_area": disease,
        "candidate_protein_sequence_length": len(candidate_sequence),
        "candidate_protein_sequence_quality": sequence_quality,
        "protein_natural_existence_probability": probability,
        "probability_label": "high" if probability >= 0.9 else "uncertain",
        "natural_existence_rationale": (
            _sequence_rationale(gene, candidate_sequence, sequence_quality)
        ),
        "druggability_score_0_to_100": score,
        "druggability_rationale": rationale,
        "key_risks": risks,
        "recommended_next_checks": [
            "Map gene symbol to UniProt accession and Ensembl protein ID.",
            "Verify protein sequence existence and isoform context.",
            "Cross-check target-disease evidence in Open Targets and GWAS Catalog.",
            "Validate tissue/cell-type expression with GTEx or single-cell data.",
        ],
        "heart_expression_level": heart_expression,
        "verified_reference_count": verified_refs,
    }


def _gwas_strength(evidence: list[dict[str, Any]], disease: str) -> str:
    disease = disease.lower()
    for item in evidence:
        if item.get("tool_name") != "querygwasdata" or not item.get("ok"):
            continue
        for assoc in item.get("payload", {}).get("associations", []):
            if disease in assoc.get("disease_area", "").lower():
                return str(assoc.get("evidence_strength", "unknown"))
    return "unknown"


def _heart_expression_level(evidence: list[dict[str, Any]]) -> str:
    for item in evidence:
        if item.get("tool_name") != "query_expression_atlas" or not item.get("ok"):
            continue
        for profile in item.get("payload", {}).get("expression_profiles", []):
            if "heart" in profile.get("tissue", "").lower():
                return str(profile.get("expression_level", "unknown"))
    return "unknown"


def _verified_reference_count(evidence: list[dict[str, Any]]) -> int:
    return sum(
        1
        for item in evidence
        if item.get("tool_name") == "verify_literature_reference"
        and item.get("payload", {}).get("verified") is True
    )


def _protein_sequence_quality(sequence: str) -> dict[str, Any]:
    if not sequence:
        return {
            "mode": "gene_symbol_only",
            "valid_amino_acid_alphabet": None,
            "length_plausible": None,
            "natural_probability": 0.99,
            "notes": "No generated protein sequence was provided; assessment falls back to target gene evidence.",
        }

    canonical = set("ACDEFGHIKLMNPQRSTVWY")
    invalid = sorted(set(sequence) - canonical)
    length = len(sequence)
    length_plausible = 30 <= length <= 5000
    valid_alphabet = not invalid
    if valid_alphabet and length_plausible:
        probability = 0.35
    elif valid_alphabet:
        probability = 0.18
    else:
        probability = 0.03
    return {
        "mode": "generated_sequence",
        "valid_amino_acid_alphabet": valid_alphabet,
        "invalid_characters": invalid,
        "length": length,
        "length_plausible": length_plausible,
        "natural_probability": probability,
        "notes": (
            "Local fallback cannot search sequence databases; it only checks amino-acid alphabet and length plausibility. "
            "GPT-5.5 or a real UniProt/BLAST check should be used for production evidence."
        ),
    }


def _sequence_rationale(gene: str, sequence: str, quality: dict[str, Any]) -> str:
    if not sequence:
        return (
            f"The target is represented by gene symbol {gene}. In this demo, known mock targets with "
            "GWAS/expression/literature evidence are treated as likely natural proteins. Production validation "
            "should map gene symbol to UniProt/Ensembl and verify sequence existence."
        )
    return (
        "A generated protein sequence was provided, so the natural-existence estimate is sequence-aware. "
        f"Alphabet validity={quality.get('valid_amino_acid_alphabet')}, length={quality.get('length')}, "
        f"length_plausible={quality.get('length_plausible')}. This is not a substitute for UniProt/BLAST; "
        "it is a first-pass AI reasoning gate before database verification."
    )
