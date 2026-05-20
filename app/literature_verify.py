from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

from app.config import load_settings
from app.tool_factory import ToolSpec
from app.tools import registry


PMID_RE = re.compile(r"^\d{6,10}$")
DOI_RE = re.compile(r"10\.\d{4,9}/\S+", re.IGNORECASE)


def _http_get_json(url: str, timeout: float, headers: dict[str, str] | None = None) -> dict[str, Any]:
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - user-controlled URLs are not accepted.
        return json.loads(response.read().decode("utf-8"))


def _http_get_text(url: str, timeout: float, headers: dict[str, str] | None = None) -> str:
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - user-controlled URLs are not accepted.
        return response.read().decode("utf-8", errors="replace")


@registry.register(
    ToolSpec(
        name="verify_literature_reference",
        description=(
            "Verify a literature reference against real external metadata APIs. Accepts PMID, DOI, "
            "or title text and returns normalized metadata plus verification confidence."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "identifier": {"type": "string"},
                "expected_title": {"type": "string"},
            },
            "required": ["identifier"],
        },
        output_schema={
            "type": "object",
            "required": ["verified", "source", "identifier", "metadata"],
        },
        tags=("literature", "verification", "real_api", "guardrail"),
        version="1.0.0",
        risk_level="high",
        implementation="real_api_with_fallback",
    )
)
def verify_literature_reference(identifier: str, expected_title: str = "") -> dict[str, Any]:
    settings = load_settings()
    identifier = identifier.strip()
    if not settings.enable_literature_verification:
        return {
            "verified": False,
            "source": "disabled",
            "identifier": identifier,
            "metadata": {},
            "warnings": ["Literature verification is disabled by ENABLE_LITERATURE_VERIFICATION=false."],
        }

    errors: list[str] = []
    for verifier in (_verify_with_crossref, _verify_with_europe_pmc, _verify_with_ncbi_pubmed):
        try:
            result = verifier(identifier, expected_title, settings.literature_verify_timeout_seconds)
            if result.get("verified"):
                return result
            errors.extend(result.get("warnings", []))
        except Exception as exc:  # noqa: BLE001 - external API failures should degrade gracefully.
            errors.append(f"{verifier.__name__}: {exc}")

    return {
        "verified": False,
        "source": "verification_failed",
        "identifier": identifier,
        "metadata": {},
        "warnings": errors or ["No verifier returned a positive match."],
    }


def _verify_with_europe_pmc(identifier: str, expected_title: str, timeout: float) -> dict[str, Any]:
    settings = load_settings()
    query = _query_for_identifier(identifier)
    params = urllib.parse.urlencode({"query": query, "format": "json", "pageSize": "1"})
    url = f"{settings.europe_pmc_base_url}/search?{params}"
    payload = _http_get_json(url, timeout=timeout, headers={"User-Agent": "ai-scientist-target-agent/1.0"})
    result_list = payload.get("resultList", {}).get("result", [])
    if not result_list:
        return _unverified("Europe PMC", identifier, "No result found.")
    item = result_list[0]
    metadata = {
        "pmid": item.get("pmid"),
        "pmcid": item.get("pmcid"),
        "doi": item.get("doi"),
        "title": item.get("title"),
        "journal": item.get("journalTitle"),
        "year": _safe_int(item.get("pubYear")),
        "abstract_snippet": _snippet(item.get("abstractText") or ""),
        "url": f"https://europepmc.org/article/MED/{item.get('pmid')}" if item.get("pmid") else None,
    }
    return {
        "verified": True,
        "source": "Europe PMC",
        "identifier": identifier,
        "metadata": metadata,
        "match_confidence": _title_confidence(expected_title, metadata.get("title") or ""),
        "warnings": [],
    }


def _verify_with_ncbi_pubmed(identifier: str, expected_title: str, timeout: float) -> dict[str, Any]:
    settings = load_settings()
    pmid = identifier if PMID_RE.match(identifier) else _lookup_pmid_with_ncbi(identifier, timeout)
    if not pmid:
        return _unverified("NCBI PubMed", identifier, "Could not resolve PMID.")

    params = {
        "db": "pubmed",
        "id": pmid,
        "retmode": "xml",
        "tool": settings.ncbi_tool,
    }
    if settings.ncbi_email:
        params["email"] = settings.ncbi_email
    if settings.ncbi_api_key:
        params["api_key"] = settings.ncbi_api_key
    url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + urllib.parse.urlencode(params)
    xml_text = _http_get_text(url, timeout=timeout, headers={"User-Agent": "ai-scientist-target-agent/1.0"})
    root = ET.fromstring(xml_text)
    article = root.find(".//PubmedArticle")
    if article is None:
        return _unverified("NCBI PubMed", identifier, "No PubmedArticle in response.")

    title = _text(article.find(".//ArticleTitle"))
    journal = _text(article.find(".//Journal/Title"))
    year = _safe_int(_text(article.find(".//PubDate/Year")))
    doi = None
    for article_id in article.findall(".//ArticleId"):
        if article_id.attrib.get("IdType") == "doi":
            doi = article_id.text
            break
    abstract = " ".join(_text(node) for node in article.findall(".//AbstractText") if _text(node))
    metadata = {
        "pmid": pmid,
        "doi": doi,
        "title": title,
        "journal": journal,
        "year": year,
        "abstract_snippet": _snippet(abstract),
        "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
    }
    return {
        "verified": bool(title),
        "source": "NCBI PubMed",
        "identifier": identifier,
        "metadata": metadata,
        "match_confidence": _title_confidence(expected_title, title),
        "warnings": [],
    }


def _verify_with_crossref(identifier: str, expected_title: str, timeout: float) -> dict[str, Any]:
    doi_match = DOI_RE.search(identifier)
    if not doi_match:
        return _search_crossref_by_title(identifier, expected_title, timeout)
    doi = _normalize_doi(doi_match.group(0))
    settings = load_settings()
    params = {}
    if settings.crossref_mailto:
        params["mailto"] = settings.crossref_mailto
    query = urllib.parse.urlencode(params)
    url = _crossref_url(f"/works/{urllib.parse.quote(doi, safe='')}", params)
    payload = _http_get_json(url, timeout=timeout, headers=_crossref_headers())
    message = payload.get("message", {})
    metadata = _metadata_from_crossref_message(message)
    confidence = _title_confidence(expected_title, metadata.get("title") or "")
    return {
        "verified": bool(message.get("DOI")) and confidence >= 0.2,
        "source": "Crossref",
        "identifier": identifier,
        "metadata": metadata,
        "match_confidence": confidence,
        "warnings": [] if confidence >= 0.2 else ["DOI exists, but title confidence is low."],
    }


@registry.register(
    ToolSpec(
        name="search_crossref_literature",
        description=(
            "Search Crossref's free Works API for real literature metadata by title or bibliographic query. "
            "Use this to verify whether an AI-generated reference likely exists."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "rows": {"type": "integer"},
            },
            "required": ["query"],
        },
        output_schema={
            "type": "object",
            "required": ["query", "source", "items"],
        },
        tags=("literature", "crossref", "real_api", "verification"),
        version="1.0.0",
        risk_level="medium",
        implementation="real_api",
    )
)
def search_crossref_literature(query: str, rows: int = 3) -> dict[str, Any]:
    settings = load_settings()
    rows = max(1, min(int(rows), 10))
    params: dict[str, str] = {
        "query.bibliographic": query,
        "rows": str(rows),
    }
    if settings.crossref_mailto:
        params["mailto"] = settings.crossref_mailto
    url = _crossref_url("/works", params)
    payload = _http_get_json(
        url,
        timeout=settings.literature_verify_timeout_seconds,
        headers=_crossref_headers(),
    )
    items = [_metadata_from_crossref_message(item) for item in payload.get("message", {}).get("items", [])]
    return {
        "query": query,
        "source": "Crossref",
        "items": items,
    }


def _search_crossref_by_title(identifier: str, expected_title: str, timeout: float) -> dict[str, Any]:
    query = expected_title or identifier
    if not query:
        return _unverified("Crossref", identifier, "No DOI or title query provided.")
    settings = load_settings()
    params: dict[str, str] = {
        "query.title": query,
        "rows": "1",
    }
    if settings.crossref_mailto:
        params["mailto"] = settings.crossref_mailto
    url = _crossref_url("/works", params)
    payload = _http_get_json(url, timeout=timeout, headers=_crossref_headers())
    items = payload.get("message", {}).get("items", [])
    if not items:
        return _unverified("Crossref", identifier, "No result found by title query.")
    metadata = _metadata_from_crossref_message(items[0])
    confidence = _title_confidence(query, metadata.get("title") or "")
    return {
        "verified": confidence >= 0.35,
        "source": "Crossref",
        "identifier": identifier,
        "metadata": metadata,
        "match_confidence": confidence,
        "warnings": [] if confidence >= 0.35 else ["Crossref title match confidence is low."],
    }


def _crossref_url(path: str, params: dict[str, str] | None = None) -> str:
    base_url = "https://api.crossref.org"
    query = urllib.parse.urlencode(params or {})
    url = f"{base_url}{path}"
    if query:
        url = f"{url}?{query}"
    return url


def _crossref_headers() -> dict[str, str]:
    settings = load_settings()
    mailto = settings.crossref_mailto or "mailto:example@example.com"
    return {"User-Agent": f"ai-scientist-target-agent/1.0 ({mailto})"}


def _metadata_from_crossref_message(message: dict[str, Any]) -> dict[str, Any]:
    title = " ".join(message.get("title", [])[:1])
    published = message.get("published-print") or message.get("published-online") or {}
    date_parts = published.get("date-parts", [[]])
    year = date_parts[0][0] if date_parts and date_parts[0] else None
    return {
        "pmid": None,
        "doi": message.get("DOI"),
        "title": title,
        "journal": " ".join(message.get("container-title", [])[:1]),
        "year": year,
        "abstract_snippet": _snippet(_strip_tags(message.get("abstract", ""))),
        "url": message.get("URL"),
        "publisher": message.get("publisher"),
        "type": message.get("type"),
        "is_referenced_by_count": message.get("is-referenced-by-count"),
    }


def _normalize_doi(value: str) -> str:
    return value.strip().rstrip(".,;)").lower()


def _lookup_pmid_with_ncbi(identifier: str, timeout: float) -> str | None:
    settings = load_settings()
    term = _query_for_identifier(identifier)
    params = {
        "db": "pubmed",
        "term": term,
        "retmode": "json",
        "retmax": "1",
        "tool": settings.ncbi_tool,
    }
    if settings.ncbi_email:
        params["email"] = settings.ncbi_email
    if settings.ncbi_api_key:
        params["api_key"] = settings.ncbi_api_key
    url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode(params)
    payload = _http_get_json(url, timeout=timeout, headers={"User-Agent": "ai-scientist-target-agent/1.0"})
    ids = payload.get("esearchresult", {}).get("idlist", [])
    return ids[0] if ids else None


def _query_for_identifier(identifier: str) -> str:
    if PMID_RE.match(identifier):
        return f"EXT_ID:{identifier}"
    doi_match = DOI_RE.search(identifier)
    if doi_match:
        return f'DOI:"{doi_match.group(0).rstrip(".,;")}"'
    return f'TITLE:"{identifier}"'


def _unverified(source: str, identifier: str, warning: str) -> dict[str, Any]:
    return {
        "verified": False,
        "source": source,
        "identifier": identifier,
        "metadata": {},
        "warnings": [warning],
    }


def _text(node: ET.Element | None) -> str:
    if node is None:
        return ""
    return "".join(node.itertext()).strip()


def _safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _snippet(text: str, limit: int = 420) -> str:
    clean = " ".join(text.split())
    return clean if len(clean) <= limit else clean[: limit - 3] + "..."


def _strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text)


def _title_confidence(expected_title: str, observed_title: str) -> float:
    if not expected_title:
        return 1.0 if observed_title else 0.0
    expected = set(re.findall(r"[a-z0-9]+", expected_title.lower()))
    observed = set(re.findall(r"[a-z0-9]+", observed_title.lower()))
    if not expected or not observed:
        return 0.0
    return round(len(expected & observed) / len(expected | observed), 3)
