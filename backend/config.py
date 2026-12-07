"""Configuration for the Groww Mutual Fund FAQ assistant (HDFC AMC).

Values are read from environment variables (see ``.env.example``) with
demo-safe defaults so the application can start before the vector index is
built. The five approved Groww pages live here and nowhere else: every other
module imports its allowlist from this file.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip()


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (BASE_DIR / path)


# --- Runtime ---------------------------------------------------------------
APP_ENV = _env_str("APP_ENV", "demo")
LOG_LEVEL = _env_str("LOG_LEVEL", "INFO").upper()
DEMO_DEBUG = _env_bool("DEMO_DEBUG", False)

# --- Paths -----------------------------------------------------------------
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CHUNKS_DIR = DATA_DIR / "chunks"
CHROMA_PATH = _resolve_path(_env_str("CHROMA_PATH", str(DATA_DIR / "chroma")))
CHUNKS_FILE = CHUNKS_DIR / "chunks.jsonl"
INGESTION_REPORT = RAW_DIR / "ingestion_report.json"
BUILD_MANIFEST = CHROMA_PATH / "build_manifest.json"

# --- Product metadata ------------------------------------------------------
AMC_NAME = "HDFC Mutual Fund"
DISCLAIMER = "Facts-only. No investment advice."
DISCLAIMER_LONG = (
    "Facts-only. No investment advice. Answers are based on approved public "
    "Groww pages and include a source link."
)

# The corpus is exactly these five public Groww pages. Do not add pages and do
# not follow links found inside them.
SOURCE_PAGES: list[dict[str, Any]] = [
    {
        "doc_id": "hdfc-mutual-funds-amc",
        "url": "https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
        "page_title": "HDFC Mutual Fund",
        "page_type": "amc",
        "scheme_name": None,
        "category": "AMC",
    },
    {
        "doc_id": "hdfc-large-cap-direct-growth",
        "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "page_title": "HDFC Large Cap Fund Direct Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC Large Cap Fund Direct Growth",
        "category": "Large Cap",
    },
    {
        "doc_id": "hdfc-flexi-cap-direct-growth",
        "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
        "page_title": "HDFC Flexi Cap Direct Plan Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC Flexi Cap Direct Plan Growth",
        "category": "Flexi Cap",
    },
    {
        "doc_id": "hdfc-elss-tax-saver-direct-growth",
        "url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
        "page_title": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
        "category": "ELSS",
    },
    {
        "doc_id": "hdfc-mid-cap-direct-growth",
        "url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
        "page_title": "HDFC Mid Cap Fund Direct Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC Mid Cap Fund Direct Growth",
        "category": "Mid Cap",
    },
]

APPROVED_URLS: frozenset[str] = frozenset(page["url"] for page in SOURCE_PAGES)
AMC_PAGE = SOURCE_PAGES[0]
SCHEME_NAMES: tuple[str, ...] = tuple(
    page["scheme_name"] for page in SOURCE_PAGES if page["scheme_name"]
)

EXAMPLES: tuple[str, ...] = (
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the exit load for HDFC Mid Cap Fund Direct Growth?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?",
)

# --- External links --------------------------------------------------------
EDUCATION_URL = _env_str("EDUCATION_URL", "https://investor.sebi.gov.in/")
EDUCATION_TITLE = "SEBI Investor Education"
ALLOWED_CITATION_URLS: frozenset[str] = APPROVED_URLS | {EDUCATION_URL}

# --- Models ----------------------------------------------------------------
EMBEDDING_MODEL = _env_str("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
EMBEDDING_DIM = 384
GROQ_MODEL = _env_str("GROQ_MODEL", "qwen/qwen3.8-27b")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

# --- Vector store ----------------------------------------------------------
CHROMA_COLLECTION = _env_str("CHROMA_COLLECTION", "hdfc_mf_faq")

# --- Serverless (Vercel) ----------------------------------------------------
# The ONNX export of the same all-MiniLM-L6-v2 model plus a precomputed chunk
# index lets the app run where PyTorch/ChromaDB are too large.
MODEL_DIR = BASE_DIR / "models" / "all-MiniLM-L6-v2"
STATIC_INDEX_FILE = DATA_DIR / "static_index.json"
USE_STATIC_INDEX = _env_bool(
    "USE_STATIC_INDEX",
    bool(os.getenv("VERCEL"))
    or (STATIC_INDEX_FILE.exists() and not BUILD_MANIFEST.exists()),
)

# --- Retrieval -------------------------------------------------------------
TOP_K = _env_int("TOP_K", 4)
MIN_RELEVANCE = _env_float("MIN_RELEVANCE", 0.30)
# Cosine distance cutoff equivalent to MIN_RELEVANCE (1 - similarity).
MAX_DISTANCE = round(1.0 - MIN_RELEVANCE, 4)
MAX_CONTEXT_CHARS = _env_int("MAX_CONTEXT_CHARS", 6000)

# --- Chunking --------------------------------------------------------------
CHUNK_SIZE = _env_int("CHUNK_SIZE", 900)
CHUNK_OVERLAP = _env_int("CHUNK_OVERLAP", 180)
MIN_CHUNK_SIZE = _env_int("MIN_CHUNK_SIZE", 100)

# --- Freshness and limits --------------------------------------------------
SOURCE_UPDATED_AT = _env_str("SOURCE_UPDATED_AT", "2026-12-06")
MAX_MESSAGE_LENGTH = _env_int("MAX_MESSAGE_LENGTH", 500)
LLM_TEMPERATURE = _env_float("LLM_TEMPERATURE", 0.0)
LLM_MAX_TOKENS = _env_int("LLM_MAX_TOKENS", 220)
LLM_TIMEOUT_SECONDS = _env_float("LLM_TIMEOUT_SECONDS", 20.0)

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def get_page(doc_id: str) -> dict[str, Any] | None:
    """Return the approved source page for ``doc_id``, or ``None``."""
    for page in SOURCE_PAGES:
        if page["doc_id"] == doc_id:
            return page
    return None


def get_page_by_url(url: str) -> dict[str, Any] | None:
    """Return the approved source page for ``url``, or ``None``."""
    for page in SOURCE_PAGES:
        if page["url"] == url:
            return page
    return None


def is_source_url(url: str) -> bool:
    return url in APPROVED_URLS


def is_education_url(url: str) -> bool:
    return url == EDUCATION_URL


def is_allowed_citation_url(url: str) -> bool:
    return url in ALLOWED_CITATION_URLS


def validate_config() -> list[str]:
    """Return a list of configuration problems. Empty list means valid."""
    problems: list[str] = []

    if len(SOURCE_PAGES) != 5:
        problems.append(f"Expected exactly 5 source pages, found {len(SOURCE_PAGES)}.")
    if len(APPROVED_URLS) != len(SOURCE_PAGES):
        problems.append("Source page URLs are not unique.")
    for page in SOURCE_PAGES:
        url = str(page.get("url", ""))
        if not url.startswith("https://groww.in/"):
            problems.append(f"Source URL is not an approved https Groww URL: {url}")
        if not page.get("doc_id"):
            problems.append(f"Source page is missing doc_id: {url}")

    if not EDUCATION_URL.startswith("https://"):
        problems.append("EDUCATION_URL must use https.")

    if CHUNK_SIZE <= 0:
        problems.append("CHUNK_SIZE must be positive.")
    if CHUNK_OVERLAP < 0 or CHUNK_OVERLAP >= CHUNK_SIZE:
        problems.append("CHUNK_OVERLAP must be >= 0 and less than CHUNK_SIZE.")
    if not 1 <= TOP_K <= 10:
        problems.append("TOP_K must be between 1 and 10.")
    if not 0.0 <= MIN_RELEVANCE <= 1.0:
        problems.append("MIN_RELEVANCE must be between 0.0 and 1.0.")
    if MAX_CONTEXT_CHARS <= 0:
        problems.append("MAX_CONTEXT_CHARS must be positive.")
    if MAX_MESSAGE_LENGTH <= 0:
        problems.append("MAX_MESSAGE_LENGTH must be positive.")
    if not _DATE_RE.match(SOURCE_UPDATED_AT):
        problems.append("SOURCE_UPDATED_AT must use YYYY-MM-DD.")
    if len(EXAMPLES) != 3:
        problems.append("Exactly three example questions are required.")

    return problems
