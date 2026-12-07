"""Stage 1 — Loading.

Fetch and extract the five approved public Groww pages into normalized,
metadata-rich documents. No crawling, no extra pages, no third-party sources.

Scheme pages embed structured facts in ``__NEXT_DATA__`` (``mfServerSideData``).
We use those for exact numbers (expense ratio, exit load, minimum SIP, lock-in,
benchmark) and the visible narrative for explanatory text. Return tables,
holdings, comparison widgets, and contact details are deliberately excluded.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any

import requests
from bs4 import BeautifulSoup

from backend import config

logger = logging.getLogger("groww_faq.loader")

USER_AGENT = "GrowwFAQBot/0.1 (local facts-only demo; +https://groww.in/)"
REQUEST_TIMEOUT_SECONDS = 30
MAX_RETRIES = 2
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MIN_TEXT_CHARS = 200

_CHROME_CLASS_HINTS = ("header2025", "footer", "cookie", "breadcrumb")
_DROP_TAGS = ("script", "style", "noscript", "svg", "iframe", "form")
_RISK_RE = re.compile(
    r"^(Very High|Moderately High|High|Moderate|Low|Very Low)\s+Risk$", re.IGNORECASE
)

# The "About" paragraph on Groww restates the AMC's total AUM as if it were the
# scheme's AUM and can name a stale fund manager. Both conflict with the
# structured facts block, so those sentences are dropped.
_DROP_ABOUT_SENTENCES = ("asset under management", "current fund manager")


class LoadingError(RuntimeError):
    """Raised when a page cannot be loaded or extracted."""


# ---------------------------------------------------------------------------
# Fetch
# ---------------------------------------------------------------------------
def fetch_html(url: str) -> str:
    """Fetch ``url`` after checking it against the approved allowlist."""
    if url not in config.APPROVED_URLS:
        raise LoadingError(f"URL is not in the approved allowlist: {url}")

    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = requests.get(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            if response.status_code != 200:
                raise LoadingError(f"HTTP {response.status_code} for {url}")
            if len(response.content) > MAX_RESPONSE_BYTES:
                raise LoadingError(f"Response exceeds {MAX_RESPONSE_BYTES} bytes: {url}")
            return response.text
        except (requests.RequestException, LoadingError) as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                time.sleep(1.5 * (attempt + 1))
                continue
    raise LoadingError(f"Failed to fetch {url}: {last_error}")


# ---------------------------------------------------------------------------
# HTML helpers
# ---------------------------------------------------------------------------
def _visible_lines(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_DROP_TAGS):
        tag.decompose()

    for element in list(soup.find_all(True)):
        if element.attrs is None:
            continue
        classes = " ".join(element.get("class", [])).lower()
        if any(hint in classes for hint in _CHROME_CLASS_HINTS):
            element.decompose()

    root = soup.find("main") or soup.find("article") or soup.body
    if root is None:
        raise LoadingError("No body content found")

    raw = root.get_text("\n", strip=True)
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    raw = re.sub(r"[ \t\u00a0]+", " ", raw)
    lines = [line.strip() for line in raw.split("\n")]
    return [line for line in lines if line]


def _next_data(html: str) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")
    script = soup.find("script", id="__NEXT_DATA__")
    if not script or not script.string:
        return None
    try:
        return json.loads(script.string)
    except json.JSONDecodeError:
        return None


def _scheme_data(html: str) -> dict[str, Any] | None:
    data = _next_data(html)
    if not data:
        return None
    return (
        data.get("props", {})
        .get("pageProps", {})
        .get("mfServerSideData")
    )


def _find_line(lines: list[str], target: str, start: int = 0) -> int:
    needle = target.strip().lower()
    for index in range(start, len(lines)):
        if lines[index].strip().lower() == needle:
            return index
    return -1


def _section(
    lines: list[str],
    heading: str,
    stop_headings: tuple[str, ...],
    *,
    max_lines: int = 60,
) -> list[str]:
    """Return ``heading`` and following lines until a stop heading."""
    start = _find_line(lines, heading)
    if start < 0:
        return []
    stops = {s.strip().lower() for s in stop_headings}
    out: list[str] = []
    for line in lines[start : start + max_lines]:
        if out and line.strip().lower() in stops:
            break
        out.append(line)
    return out


def _fmt_number(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number.is_integer():
        return f"{int(number):,}"
    return f"{number:,.2f}"


def _fmt_inr(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return f"₹{number:,.2f}"


def _format_lock_in(lock_in: Any) -> str:
    if not isinstance(lock_in, dict):
        return "None"
    years = lock_in.get("years") or 0
    months = lock_in.get("months") or 0
    days = lock_in.get("days") or 0
    parts: list[str] = []
    if years:
        parts.append(f"{years} year" + ("s" if years != 1 else ""))
    if months:
        parts.append(f"{months} month" + ("s" if months != 1 else ""))
    if days:
        parts.append(f"{days} day" + ("s" if days != 1 else ""))
    return ", ".join(parts) if parts else "None"


def _clean_about(lines: list[str]) -> list[str]:
    """Drop stale or misleading sentences from the Groww "About" paragraph."""
    cleaned: list[str] = []
    for line in lines:
        sentences = re.split(r"(?<=[.!?])\s+", line)
        kept = [
            sentence
            for sentence in sentences
            if not any(hint in sentence.lower() for hint in _DROP_ABOUT_SENTENCES)
        ]
        joined = " ".join(kept).strip()
        if joined:
            cleaned.append(joined)
    return cleaned


def _extract_riskometer(lines: list[str]) -> str | None:
    for line in lines[:25]:
        match = _RISK_RE.match(line.strip())
        if match:
            return f"{match.group(1)} Risk"
    return None


def _clean_exit_load(value: Any) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text or "Not stated on the approved page"


# ---------------------------------------------------------------------------
# Text composition
# ---------------------------------------------------------------------------
def _build_scheme_text(html: str, page: dict[str, Any], lines: list[str]) -> str:
    mf = _scheme_data(html) or {}

    scheme_name = mf.get("scheme_name") or page.get("scheme_name") or page.get("page_title") or "Unknown scheme"
    fund_house = mf.get("fund_house") or config.AMC_NAME
    category = mf.get("category") or ""
    sub_category = mf.get("sub_category") or page.get("category", "")
    category_text = " — ".join(part for part in (category, sub_category) if part)

    facts: list[tuple[str, str]] = [
        ("Scheme name", str(scheme_name)),
        ("Fund house", str(fund_house)),
        ("Category", category_text or str(page.get("category", ""))),
    ]

    if mf.get("expense_ratio") not in (None, ""):
        facts.append(("Expense ratio", f"{float(mf['expense_ratio']):.2f}%"))
    if mf.get("exit_load"):
        facts.append(("Exit load", _clean_exit_load(mf["exit_load"])))
    if mf.get("min_sip_investment") is not None:
        facts.append(
            ("Minimum SIP investment", f"₹{_fmt_number(mf['min_sip_investment'])}")
        )
    if mf.get("min_investment_amount") is not None:
        facts.append(
            (
                "Minimum lumpsum investment",
                f"₹{_fmt_number(mf['min_investment_amount'])}",
            )
        )
    if mf.get("mini_additional_investment") is not None:
        facts.append(
            (
                "Minimum additional investment",
                f"₹{_fmt_number(mf['mini_additional_investment'])}",
            )
        )
    if mf.get("benchmark_name"):
        facts.append(("Fund benchmark", str(mf["benchmark_name"])))
    facts.append(("Lock-in period", _format_lock_in(mf.get("lock_in"))))

    riskometer = _extract_riskometer(lines)
    if riskometer:
        facts.append(("Riskometer", riskometer))

    if mf.get("fund_manager"):
        facts.append(("Fund manager", str(mf["fund_manager"])))
    if mf.get("launch_date"):
        facts.append(("Launch date", str(mf["launch_date"])))
    if mf.get("aum") is not None:
        facts.append(("Assets under management (AUM)", f"₹{_fmt_number(mf['aum'])} Cr"))
    if mf.get("nav") is not None:
        nav = f"₹{_fmt_number(mf['nav'])}"
        if mf.get("nav_date"):
            nav += f" as of {mf['nav_date']}"
        facts.append(("NAV", nav))
    if mf.get("stamp_duty"):
        facts.append(("Stamp duty", _clean_exit_load(mf["stamp_duty"])))

    parts: list[str] = [
        f"Key facts — {scheme_name}",
        *(f"{label}: {value}" for label, value in facts),
    ]

    minimum_investments = _section(
        lines,
        "Minimum investments",
        ("Understand terms", "Annualised returns", "Exit load, stamp duty and tax", "About"),
        max_lines=12,
    )
    if minimum_investments:
        parts.extend(["", *minimum_investments])

    exit_section = _section(
        lines,
        "Exit load, stamp duty and tax",
        (
            "Check past data",
            "Compare similar funds",
            "Fund management",
            "About",
            "Tax implication",
        ),
        max_lines=12,
    )
    if exit_section:
        parts.extend(["", *exit_section])

    about = _section(
        lines, "About", ("Investment Objective", "Fund benchmark"), max_lines=10
    )
    about = _clean_about(about)
    if about:
        parts.extend(["", *about])

    objective = _section(
        lines, "Investment Objective", ("Fund benchmark",), max_lines=6
    )
    if objective:
        parts.extend(["", *objective])

    benchmark = _section(
        lines,
        "Fund benchmark",
        ("Scheme Information Document(SID)", "Fund house"),
        max_lines=3,
    )
    if benchmark:
        parts.extend(["", *benchmark])

    # Fund house summary: keep only names and dates, never contact details.
    fund_house_lines: list[str] = []
    start = _find_line(lines, "Fund house")
    if start >= 0:
        for line in lines[start : start + 16]:
            if line.lower() in {"phone", "e-mail", "email", "address", "website"}:
                break
            fund_house_lines.append(line)
    if fund_house_lines:
        parts.extend(["", *fund_house_lines])

    return "\n".join(parts).strip()


def _build_amc_text(page: dict[str, Any], lines: list[str]) -> str:
    parts: list[str] = [
        "HDFC Mutual Fund — AMC overview",
        f"Mutual fund name: {config.AMC_NAME}",
        f"Asset management company: {config.AMC_NAME}",
    ]

    key_start = _find_line(lines, "Key information")
    if key_start >= 0:
        for line in lines[key_start : key_start + 40]:
            if line.lower() in {"phone", "e-mail", "email", "address", "website"}:
                break
            if line.lower().startswith("why invest"):
                break
            parts.append(line)

    intro_start = _find_line(lines, "How to invest in HDFC Mutual Funds?")
    if intro_start >= 0:
        intro: list[str] = []
        for line in lines[intro_start : intro_start + 8]:
            if line.lower().startswith("the applicant should"):
                break
            intro.append(line)
        if intro:
            parts.extend(["", *intro])

    return "\n".join(parts).strip()


def extract_main_text(html: str, page_type: str = "scheme") -> str:
    """Extract normalized text for a scheme or AMC page."""
    lines = _visible_lines(html)
    if page_type == "amc":
        text = _build_amc_text({"page_type": page_type}, lines)
    else:
        text = _build_scheme_text(html, {"page_type": page_type}, lines)

    text = re.sub(r"\n{3,}", "\n\n", text)
    if len(text) < MIN_TEXT_CHARS:
        raise LoadingError(
            f"Extracted text is too short ({len(text)} chars, minimum {MIN_TEXT_CHARS})"
        )
    return text


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
def _content_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_page(page: dict[str, Any]) -> dict[str, Any]:
    """Load, extract, and normalize one approved page."""
    url = page["url"]
    html = fetch_html(url)
    lines = _visible_lines(html)

    if page["page_type"] == "amc":
        text = _build_amc_text(page, lines)
    else:
        text = _build_scheme_text(html, page, lines)
    text = re.sub(r"\n{3,}", "\n\n", text)

    if len(text) < MIN_TEXT_CHARS:
        raise LoadingError(
            f"{page['doc_id']}: extracted text is too short ({len(text)} chars)"
        )

    now = datetime.now(timezone.utc)
    return {
        "doc_id": page["doc_id"],
        "source_url": url,
        "page_title": page["page_title"],
        "page_type": page["page_type"],
        "scheme_name": page["scheme_name"],
        "category": page["category"],
        "amc": config.AMC_NAME,
        "text": text,
        "fetched_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "ingested_at": config.SOURCE_UPDATED_AT,
        "content_hash": _content_hash(text),
        "http_status": 200,
        "extraction_warnings": [],
    }


def load_all_pages() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load all five approved pages and return documents plus a report."""
    documents: list[dict[str, Any]] = []
    report: dict[str, Any] = {
        "loaded": [],
        "failed": [],
        "warnings": [],
        "ingested_at": config.SOURCE_UPDATED_AT,
    }

    for page in config.SOURCE_PAGES:
        try:
            document = load_page(page)
        except Exception as exc:  # noqa: BLE001 - report per-page failures
            logger.error("load failed for %s: %s", page["doc_id"], exc)
            report["failed"].append({"doc_id": page["doc_id"], "url": page["url"], "error": str(exc)})
            continue

        documents.append(document)
        report["loaded"].append(page["doc_id"])
        for warning in document["extraction_warnings"]:
            report["warnings"].append({"doc_id": page["doc_id"], "warning": warning})

    if len(documents) < 3:
        raise LoadingError(
            f"Only {len(documents)} of 5 documents loaded; need at least 3 to build the index"
        )

    return documents, report


def save_documents(documents: list[dict[str, Any]], report: dict[str, Any]) -> None:
    """Write one JSON file per document plus the ingestion report."""
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    for document in documents:
        path = config.RAW_DIR / f"{document['doc_id']}.json"
        path.write_text(
            json.dumps(document, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("wrote %s (%d chars)", path.name, len(document["text"]))

    report_path = config.RAW_DIR / "ingestion_report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("wrote %s", report_path.name)


def run() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load all pages, save artifacts, and return them."""
    documents, report = load_all_pages()
    save_documents(documents, report)
    return documents, report
