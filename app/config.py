from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(path: str = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    openai_api_key: str | None
    openai_base_url: str
    gpt55_api_key: str | None
    gpt55_base_url: str
    planner_model: str
    writer_model: str
    reviewer_model: str
    druggability_model: str
    app_env: str
    log_level: str
    max_review_loops: int
    enable_hallucination_demo: bool
    enable_literature_verification: bool
    literature_verify_timeout_seconds: float
    ncbi_api_key: str | None
    ncbi_tool: str
    ncbi_email: str | None
    europe_pmc_base_url: str
    crossref_mailto: str | None
    semantic_scholar_api_key: str | None
    data_path: Path


def load_settings() -> Settings:
    _load_dotenv()
    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        gpt55_api_key=os.getenv("GPT55_API_KEY") or os.getenv("OPENAI_API_KEY") or None,
        gpt55_base_url=os.getenv("GPT55_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://direct.evolink.ai/v1")).rstrip("/"),
        planner_model=os.getenv("PLANNER_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o-mini")),
        writer_model=os.getenv("WRITER_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o-mini")),
        reviewer_model=os.getenv("REVIEWER_MODEL", "gpt-5.5"),
        druggability_model=os.getenv("DRUGGABILITY_MODEL", os.getenv("REVIEWER_MODEL", "gpt-5.5")),
        app_env=os.getenv("APP_ENV", "development"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        max_review_loops=int(os.getenv("MAX_REVIEW_LOOPS", "2")),
        enable_hallucination_demo=_bool_env("ENABLE_HALLUCINATION_DEMO", False),
        enable_literature_verification=_bool_env("ENABLE_LITERATURE_VERIFICATION", True),
        literature_verify_timeout_seconds=float(os.getenv("LITERATURE_VERIFY_TIMEOUT_SECONDS", "8")),
        ncbi_api_key=os.getenv("NCBI_API_KEY") or None,
        ncbi_tool=os.getenv("NCBI_TOOL", "ai_scientist_target_agent"),
        ncbi_email=os.getenv("NCBI_EMAIL") or None,
        europe_pmc_base_url=os.getenv(
            "EUROPE_PMC_BASE_URL",
            "https://www.ebi.ac.uk/europepmc/webservices/rest",
        ).rstrip("/"),
        crossref_mailto=os.getenv("CROSSREF_MAILTO") or None,
        semantic_scholar_api_key=os.getenv("SEMANTIC_SCHOLAR_API_KEY") or None,
        data_path=Path(os.getenv("MOCK_BIO_DATA_PATH", "data/mock_bio_knowledge.json")),
    )
