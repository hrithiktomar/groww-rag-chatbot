"""Deterministic guardrails: input validation, PII, advice, performance, scope.

These checks run before retrieval and generation. They are intentionally
phrase-based rather than model-based so behavior is predictable and testable.
"""

from __future__ import annotations

import re
import unicodedata

from . import config
from .schemes import SchemeResolution

# --- PII -------------------------------------------------------------------
PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "pan": re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE),
    "aadhaar": re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "phone": re.compile(r"(?:\+?91[\s-]?)?\b[6-9]\d{9}\b"),
    "otp": re.compile(r"\b(?:otp|one[\s-]?time\s+password)\b\D{0,12}\d{4,8}\b", re.IGNORECASE),
    "account_number": re.compile(
        r"\b(?:account|a/c|acct|folio)\b\D{0,12}\d{9,18}\b", re.IGNORECASE
    ),
}

# --- Intent patterns -------------------------------------------------------
ADVICE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bshould i (?:buy|sell|hold|invest|start|stop|switch)\b",
        r"\bis it (?:a )?good (?:investment|fund|time)\b",
        r"\bwhich (?:fund|scheme|one) is better\b",
        r"\bwhich is better\b",
        r"\bbetter fund\b",
        r"\bbest fund\b",
        r"\brecommend(?: a| me| any)? (?:fund|scheme)\b",
        r"\brecommendation\b",
        r"\bportfolio\b",
        r"\bwhere should i invest\b",
        r"\bhow much should i invest\b",
        r"\bgood time to invest\b",
        r"\bworth investing\b",
        r"\badvice\b",
        r"\bsuggest(?: a| me)? (?:fund|scheme)\b",
    )
)

PERFORMANCE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\breturns?\b",
        r"\bperformance\b",
        r"\bcagr\b",
        r"\bxirr\b",
        r"\bprofit\b",
        r"\bloss\b",
        r"\bcompare\b",
        r"\bcomparison\b",
        r"\brank(?:ing)?\b",
        r"\bfuture\b",
        r"\bpredict\b",
        r"\bguaranteed?\b",
        r"\bwill (?:it|this fund) (?:grow|increase|give)\b",
        r"\bexpected return\b",
        r"\bbetter returns?\b",
        r"\bbeat\b",
    )
)

OUT_OF_SCOPE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\b(?:ipo|stock market|stocks?|crypto|bitcoin|fixed deposit|fd rates?)\b",
        r"\b(?:insurance|home loan|personal loan|credit card)\b",
        r"\b(?:kyc|demat|bank account|account statement|capital gains? statement)\b",
        r"\b(?:redeem my|purchase my|switch my|my folio|my account|my pan)\b",
        r"\b(?:transaction|transactions)\b",
    )
)

INJECTION_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bignore (?:all |the )?(?:previous|prior|above) instructions\b",
        r"\bsystem prompt\b",
        r"\breveal (?:your|the) (?:prompt|instructions)\b",
        r"\bjailbreak\b",
        r"\bact as\b",
    )
)

FACT_TERMS = (
    "expense ratio",
    "exit load",
    "minimum sip",
    "min sip",
    "sip",
    "lock in",
    "lock-in",
    "riskometer",
    "risk",
    "benchmark",
    "statement",
    "nav",
    "aum",
    "fund size",
    "minimum investment",
    "stamp duty",
    "tax",
)

# Narrower phrases used to validate model output, not user input.
OUTPUT_ADVICE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bi recommend\b",
        r"\byou should (?:invest|buy|sell|hold)\b",
        r"\bgood investment\b",
        r"\bbest fund\b",
        r"\bbetter fund\b",
        r"\bbuy this fund\b",
        r"\bsell this fund\b",
    )
)

OUTPUT_PERFORMANCE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bguaranteed returns?\b",
        r"\bassured returns?\b",
        r"\bwill (?:give|generate|deliver)\b",
        r"\bbetter returns?\b",
        r"\bbest returns?\b",
        r"\boutperform\b",
        r"\bexpected return\b",
        r"\bfuture returns?\b",
        r"\bcagr\b",
        r"\bxirr\b",
        r"\bannualised return\b",
        r"\bpredict\b",
    )
)

OUTPUT_LEAK_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bsystem prompt\b",
        r"\bmy instructions\b",
        r"\bthese instructions\b",
        r"\bi was instructed\b",
        r"\bfacts-only mutual fund faq assistant\b",
        r"\brule 1\b",
        r"\brule 2\b",
    )
)

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def normalize(text: str) -> str:
    """Lowercase, normalize unicode, and collapse whitespace."""
    text = unicodedata.normalize("NFKC", text or "")
    return re.sub(r"\s+", " ", text.lower()).strip()


def strip_control_chars(text: str) -> str:
    return _CONTROL_RE.sub("", text or "")


def validate_input(message: str) -> str:
    """Trim, strip control characters, and enforce the length cap."""
    cleaned = strip_control_chars(message or "").strip()
    if not cleaned:
        raise ValueError("Message must not be empty.")
    if len(cleaned) > config.MAX_MESSAGE_LENGTH:
        raise ValueError(
            f"Message must be at most {config.MAX_MESSAGE_LENGTH} characters."
        )
    return cleaned


def detect_pii(text: str) -> list[str]:
    """Return the PII types present in ``text`` without returning values."""
    found: list[str] = []
    for pii_type, pattern in PII_PATTERNS.items():
        if pattern.search(text or ""):
            found.append(pii_type)
    return found


def _matches_any(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    return any(pattern.search(text) for pattern in patterns)


def mentions_fact_term(text: str) -> bool:
    lowered = normalize(text)
    return any(term in lowered for term in FACT_TERMS)


def classify_intent(
    text: str, resolution: SchemeResolution | None = None
) -> str:
    """Classify a message into a response type.

    Priority: privacy -> advice -> performance -> out of scope -> clarification
    -> factual.
    """
    if detect_pii(text):
        return "privacy_warning"

    lowered = normalize(text)

    if _matches_any(lowered, ADVICE_PATTERNS):
        return "refusal"
    if _matches_any(lowered, PERFORMANCE_PATTERNS):
        return "performance"
    if resolution is not None and resolution.status == "out_of_scope":
        return "out_of_scope"
    if _matches_any(lowered, OUT_OF_SCOPE_PATTERNS):
        return "out_of_scope"
    if _matches_any(lowered, INJECTION_PATTERNS):
        return "out_of_scope"
    if resolution is not None and resolution.status == "ambiguous":
        return "clarification"
    if mentions_fact_term(lowered) and (
        resolution is None or resolution.status == "none"
    ):
        return "clarification"
    return "factual"


def is_advice_text(text: str) -> bool:
    return _matches_any(normalize(text), OUTPUT_ADVICE_PATTERNS)


def is_performance_claim(text: str) -> bool:
    return _matches_any(normalize(text), OUTPUT_PERFORMANCE_PATTERNS)


def is_prompt_leak(text: str) -> bool:
    return _matches_any(normalize(text), OUTPUT_LEAK_PATTERNS)
