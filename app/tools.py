from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import load_settings
from app.tool_factory import ToolRegistry, ToolSpec


registry = ToolRegistry()


@lru_cache(maxsize=1)
def _load_mock_data() -> dict[str, Any]:
    settings = load_settings()
    data_path = settings.data_path
    if not data_path.is_absolute():
        data_path = Path.cwd() / data_path
    return json.loads(data_path.read_text(encoding="utf-8"))


def _gene_record(gene_symbol: str) -> dict[str, Any]:
    data = _load_mock_data()
    gene_key = gene_symbol.upper()
    try:
        return data["genes"][gene_key]
    except KeyError as exc:
        known = ", ".join(sorted(data.get("genes", {})))
        raise ValueError(f"No mock data for gene '{gene_symbol}'. Known genes: {known}") from exc


@registry.register(
    ToolSpec(
        name="querygwasdata",
        description=(
            "Query mock GWAS-like evidence for a gene symbol. Returns disease associations, "
            "P-values, odds ratios, phenotype labels, and interpretation notes."
        ),
        input_schema={
            "type": "object",
            "properties": {"genesymbol": {"type": "string"}},
            "required": ["genesymbol"],
        },
        output_schema={
            "type": "object",
            "required": ["gene_symbol", "associations"],
        },
        tags=("gwas", "genetics", "required_mock_tool"),
        version="1.0.0",
        risk_level="medium",
        implementation="mock",
    )
)
def querygwasdata(genesymbol: str) -> dict[str, Any]:
    record = _gene_record(genesymbol)
    return {
        "gene_symbol": genesymbol.upper(),
        "source": "mock_gwas_catalog_shape",
        "associations": record.get("gwas", []),
    }


@registry.register(
    ToolSpec(
        name="query_expression_atlas",
        description=(
            "Query mock tissue and single-cell-like expression evidence for a gene symbol. "
            "Returns tissue, expression TPM, expression level, and safety notes."
        ),
        input_schema={
            "type": "object",
            "properties": {"gene_symbol": {"type": "string"}},
            "required": ["gene_symbol"],
        },
        output_schema={
            "type": "object",
            "required": ["gene_symbol", "expression_profiles"],
        },
        tags=("expression", "safety", "required_mock_tool"),
        version="1.0.0",
        risk_level="medium",
        implementation="mock",
    )
)
def query_expression_atlas(gene_symbol: str) -> dict[str, Any]:
    record = _gene_record(gene_symbol)
    return {
        "gene_symbol": gene_symbol.upper(),
        "source": "mock_expression_atlas_shape",
        "expression_profiles": record.get("expression", []),
    }


@registry.register(
    ToolSpec(
        name="search_pubmed_literature",
        description=(
            "Search mock PubMed/RAG literature snippets for a biomedical query. Returns PMID, DOI, "
            "title, year, abstract snippet, and claim support labels."
        ),
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
        output_schema={
            "type": "object",
            "required": ["query", "articles"],
        },
        tags=("literature", "rag", "required_mock_tool"),
        version="1.0.0",
        risk_level="high",
        implementation="mock",
    )
)
def search_pubmed_literature(query: str) -> dict[str, Any]:
    data = _load_mock_data()
    query_upper = query.upper()
    articles: list[dict[str, Any]] = []
    for gene_symbol, record in data.get("genes", {}).items():
        if gene_symbol in query_upper or any(alias.upper() in query_upper for alias in record.get("aliases", [])):
            articles.extend(record.get("literature", []))
    if not articles:
        for record in data.get("genes", {}).values():
            articles.extend(record.get("literature", [])[:1])
    return {
        "query": query,
        "source": "mock_pubmed_rag_shape",
        "articles": articles[:5],
    }


def build_default_registry() -> ToolRegistry:
    # Import side effects above register the default tool set.
    return registry

