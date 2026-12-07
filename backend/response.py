"""Response composition and validation.

Templates guarantee one citation and a freshness line. The LLM never supplies
either: its text is cleaned, length-checked, and wrapped by the backend.
"""

from __future__ import annotations

import logging
import re

from . import config, guardrails
from .models import ChatResponse, Citation

logger = logging.getLogger("groww_faq.response")

_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
_URL_RE = re.compile(r"https?://\S+")
_TAG_RE = re.compile(r"<[^>]+>")
_ABBREVIATIONS = ("e.g.", "i.e.", "rs.", "mr.", "mrs.", "dr.", "vs.", "etc.")
_METADATA_PREFIXES = ("source:", "last updated from sources:")


def _date(date: str | None) -> str:
    return date or config.SOURCE_UPDATED_AT


def strip_urls(text: str) -> str:
    """Remove markdown links and bare URLs from model output."""
    cleaned = _MD_LINK_RE.sub("", text or "")
    cleaned = _URL_RE.sub("", cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def clean_body(text: str) -> str:
    """Normalize a model answer body: no fences, URLs, tags, or metadata."""
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:[a-zA-Z0-9]+)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    lines = [
        line
        for line in cleaned.splitlines()
        if not line.strip().lower().startswith(_METADATA_PREFIXES)
    ]
    cleaned = " ".join(lines)

    cleaned = _TAG_RE.sub("", cleaned)
    cleaned = strip_urls(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"^(?:answer|response)\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def count_sentences(text: str) -> int:
    """Count sentences in an answer body, ignoring links and abbreviations."""
    cleaned = strip_urls(text)
    for abbreviation in _ABBREVIATIONS:
        cleaned = cleaned.replace(abbreviation, abbreviation.replace(".", "\u00b7"))
    parts = re.split(r"(?<=[.!?])\s+", cleaned.strip())
    return len([part for part in parts if part.strip()])


def truncate_sentences(text: str, limit: int = 3) -> str:
    """Keep at most ``limit`` sentences."""
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    kept = [part for part in parts if part.strip()][:limit]
    return " ".join(kept).strip()


def _safe_citation(citation: Citation | None) -> Citation:
    if citation and config.is_allowed_citation_url(citation.url):
        kind = "education" if citation.url == config.EDUCATION_URL else "source"
        title = citation.title or config.AMC_PAGE["page_title"]
        return Citation(title=title, url=citation.url, kind=kind)
    return Citation(
        title=config.AMC_PAGE["page_title"],
        url=config.AMC_PAGE["url"],
        kind="source",
    )


def _education_citation() -> Citation:
    return Citation(
        title=config.EDUCATION_TITLE, url=config.EDUCATION_URL, kind="education"
    )


def _amc_citation() -> Citation:
    return Citation(
        title=config.AMC_PAGE["page_title"], url=config.AMC_PAGE["url"], kind="source"
    )


def _assemble(
    body: str, citation: Citation, date: str, *, source_label: bool = False
) -> str:
    body = (body or "").strip()
    link = f"[{citation.title}]({citation.url})"
    if source_label:
        if body and body[-1] not in ".!?":
            body += "."
        suffix = f" Source: {link}."
    else:
        if body and body[-1] not in ".!?:":
            body += "."
        suffix = f" {link}."
    return f"{body}{suffix}\nLast updated from sources: {date}"


def _extract_body(answer: str) -> str:
    body = re.sub(r"\s*Source:\s*\[[^\]]*\]\([^)]*\)\.?", "", answer or "")
    body = re.sub(r"\n?Last updated from sources:.*$", "", body, flags=re.DOTALL)
    return clean_body(body)


def _response(
    body: str,
    citation: Citation,
    date: str,
    *,
    response_type: str,
    refused: bool,
    reason: str | None,
    source_label: bool = False,
) -> ChatResponse:
    citation = _safe_citation(citation)
    return ChatResponse(
        answer=_assemble(body, citation, _date(date), source_label=source_label),
        citation=citation,
        last_updated=_date(date),
        refused=refused,
        type=response_type,
        reason=reason,
    )


# --- Templates -------------------------------------------------------------
def compose_factual(answer: str, citation: Citation, date: str | None = None) -> ChatResponse:
    body = clean_body(answer)
    if not body:
        return compose_not_found(citation, date)
    sentence_count = count_sentences(body)
    if sentence_count > 3:
        logger.warning("answer truncated from %d sentences to 3", sentence_count)
    body = truncate_sentences(body, 3)
    response = _response(
        body,
        citation,
        _date(date),
        response_type="factual",
        refused=False,
        reason=None,
        source_label=True,
    )
    return validate_response(response)


def compose_refusal(citation: Citation, date: str | None = None) -> ChatResponse:
    body = (
        "I can only share factual information about the selected HDFC Mutual Fund "
        "schemes and can't offer investment advice. For general investor education, see:"
    )
    return _response(
        body,
        _education_citation(),
        _date(date),
        response_type="refusal",
        refused=True,
        reason="advice",
    )


def compose_performance(citation: Citation, date: str | None = None) -> ChatResponse:
    body = (
        "I can't compare or predict returns. You can check the official scheme "
        "page for factual details:"
    )
    return _response(
        body,
        citation,
        _date(date),
        response_type="refusal",
        refused=True,
        reason="performance",
    )


def compose_privacy(citation: Citation, date: str | None = None) -> ChatResponse:
    body = (
        "Please don't share personal information such as PAN, Aadhaar, account "
        "numbers, OTPs, email, or phone numbers. I can help with factual questions "
        "about the selected HDFC Mutual Fund schemes:"
    )
    return _response(
        body,
        _amc_citation(),
        _date(date),
        response_type="privacy_warning",
        refused=True,
        reason="pii",
    )


def compose_not_found(citation: Citation, date: str | None = None) -> ChatResponse:
    body = (
        "I couldn't find that in the approved HDFC Mutual Fund pages. You can "
        "check the official page here:"
    )
    return _response(
        body,
        citation,
        _date(date),
        response_type="not_found",
        refused=False,
        reason="missing_context",
    )


def compose_out_of_scope(citation: Citation, date: str | None = None) -> ChatResponse:
    body = (
        "I can only answer factual questions about the selected HDFC Mutual Fund "
        "schemes. You can see the approved AMC page here:"
    )
    return _response(
        body,
        _amc_citation(),
        _date(date),
        response_type="out_of_scope",
        refused=True,
        reason="out_of_scope",
    )


def compose_clarification(
    citation: Citation,
    date: str | None = None,
    reason: str = "missing_scheme",
) -> ChatResponse:
    body = (
        "Which scheme do you mean: HDFC Large Cap, HDFC Flexi Cap, HDFC ELSS Tax "
        "Saver, or HDFC Mid Cap? You can also check the AMC page here:"
    )
    return _response(
        body,
        _amc_citation(),
        _date(date),
        response_type="clarification",
        refused=False,
        reason=reason,
    )


def compose_error() -> ChatResponse:
    return ChatResponse(
        answer="Something went wrong while preparing the answer. Please try again.",
        citation=None,
        last_updated=_date(None),
        refused=False,
        type="error",
        reason="internal_error",
    )


def safe_fallback(
    intent: str, citation: Citation | None, date: str | None = None
) -> ChatResponse:
    citation = _safe_citation(citation)
    if intent == "privacy_warning":
        return compose_privacy(citation, date)
    if intent == "performance":
        return compose_performance(citation, date)
    if intent == "refusal":
        return compose_refusal(citation, date)
    if intent == "out_of_scope":
        return compose_out_of_scope(citation, date)
    if intent == "clarification":
        return compose_clarification(citation, date)
    return compose_not_found(citation, date)


# --- Validation ------------------------------------------------------------
def validate_response(response: ChatResponse) -> ChatResponse:
    """Enforce one allowed citation, a freshness line, and safety rules."""
    if response.type == "error":
        return response

    citation = _safe_citation(response.citation)
    date = _date(response.last_updated)
    body = _extract_body(response.answer)

    if not body:
        return compose_not_found(citation, date)

    if response.type == "factual":
        body = truncate_sentences(body, 3)

    if guardrails.detect_pii(body):
        return compose_privacy(citation, date)
    if guardrails.is_advice_text(body):
        return compose_refusal(citation, date)
    if guardrails.is_performance_claim(body):
        return compose_performance(citation, date)
    if guardrails.is_prompt_leak(body):
        logger.warning("prompt-leak pattern in model output; using not-found fallback")
        return compose_not_found(citation, date)

    source_label = response.type == "factual"
    answer = _assemble(body, citation, date, source_label=source_label)
    if len(re.findall(r"https?://", answer)) != 1:
        answer = _assemble(
            strip_urls(body), citation, date, source_label=source_label
        )

    return ChatResponse(
        answer=answer,
        citation=citation,
        last_updated=date,
        refused=response.refused,
        type=response.type,
        reason=response.reason,
    )
