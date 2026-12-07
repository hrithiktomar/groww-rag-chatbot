"""Scheme registry and resolver.

The registry is the single source of truth for scheme aliases. It maps a user
question to one of the five approved documents, reports ambiguity, or flags a
different AMC as out of scope.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import config

AMC_DOC_ID = "hdfc-mutual-funds-amc"

# Longer aliases are matched first. Keep these lowercase and punctuation-free.
SCHEME_ALIASES: dict[str, tuple[str, ...]] = {
    AMC_DOC_ID: (
        "hdfc mutual fund",
        "hdfc mutual funds",
        "hdfc amc",
        "hdfc fund house",
        "hdfc mf",
        "amc",
        "fund house",
    ),
    "hdfc-large-cap-direct-growth": (
        "hdfc large cap fund direct growth",
        "hdfc large cap fund",
        "hdfc large cap",
        "large cap fund",
        "large cap",
        "largecap",
    ),
    "hdfc-flexi-cap-direct-growth": (
        "hdfc flexi cap direct plan growth",
        "hdfc flexi cap fund",
        "hdfc flexi cap",
        "flexi cap fund",
        "flexi cap",
        "flexicap",
        "hdfc equity fund",
        "hdfc equity",
        "equity fund",
    ),
    "hdfc-elss-tax-saver-direct-growth": (
        "hdfc elss tax saver fund direct plan growth",
        "hdfc elss tax saver",
        "elss tax saver",
        "tax saver fund",
        "tax saver",
        "tax saving fund",
        "tax saving",
        "hdfc elss",
        "elss",
    ),
    "hdfc-mid-cap-direct-growth": (
        "hdfc mid cap fund direct growth",
        "hdfc mid cap fund",
        "hdfc mid cap",
        "mid cap fund",
        "mid cap",
        "midcap",
    ),
}

OTHER_AMC_TOKENS: tuple[str, ...] = (
    "axis",
    "sbi",
    "icici",
    "kotak",
    "nippon",
    "aditya birla",
    "birla sun life",
    "dsp",
    "franklin",
    "mirae",
    "tata",
    "uti",
    "canara",
    "hsbc",
    "invesco",
    "bandhan",
    "idfc",
    "quant",
    "parag parikh",
    "motilal oswal",
    "pgim",
    "edelweiss",
    "navi",
    "bajaj finserv",
    "360 one",
    "whiteoak",
    "helios",
    "abakkus",
    "capitalmind",
    "jio blackrock",
    "unifi",
)

SCHEME_DOC_IDS: tuple[str, ...] = tuple(
    page["doc_id"] for page in config.SOURCE_PAGES if page["page_type"] == "scheme"
)


@dataclass(frozen=True)
class SchemeResolution:
    """Result of resolving a query to an approved document."""

    status: str  # resolved | ambiguous | none | out_of_scope
    doc_id: str | None = None
    candidates: tuple[str, ...] = field(default_factory=tuple)
    matched_alias: str | None = None


def normalize(text: str) -> str:
    """Lowercase, replace punctuation with spaces, and collapse whitespace."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _alias_index() -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for doc_id, aliases in SCHEME_ALIASES.items():
        for alias in aliases:
            pairs.append((normalize(alias), doc_id))
    pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
    return pairs


_ALIAS_INDEX = _alias_index()


def _contains(haystack: str, needle: str) -> bool:
    return f" {needle} " in f" {haystack} "


def resolve_scheme(query: str) -> SchemeResolution:
    """Resolve a query to a scheme, the AMC page, ambiguity, or out of scope."""
    normalized = normalize(query)
    if not normalized:
        return SchemeResolution(status="none")

    matches: dict[str, str] = {}
    for alias, doc_id in _ALIAS_INDEX:
        if _contains(normalized, alias) and doc_id not in matches:
            matches[doc_id] = alias

    scheme_matches = {doc: alias for doc, alias in matches.items() if doc != AMC_DOC_ID}

    if len(scheme_matches) > 1:
        return SchemeResolution(
            status="ambiguous",
            candidates=tuple(sorted(scheme_matches)),
        )

    if len(scheme_matches) == 1:
        doc_id, alias = next(iter(scheme_matches.items()))
        return SchemeResolution(status="resolved", doc_id=doc_id, matched_alias=alias)

    if AMC_DOC_ID in matches:
        return SchemeResolution(
            status="resolved", doc_id=AMC_DOC_ID, matched_alias=matches[AMC_DOC_ID]
        )

    if any(_contains(normalized, token) for token in OTHER_AMC_TOKENS):
        return SchemeResolution(status="out_of_scope")

    return SchemeResolution(status="none")


def get_scheme(doc_id: str) -> dict[str, Any] | None:
    """Return the approved page for ``doc_id``."""
    return config.get_page(doc_id)


def list_schemes() -> list[dict[str, Any]]:
    """Return the four approved scheme pages."""
    return [page for page in config.SOURCE_PAGES if page["page_type"] == "scheme"]
