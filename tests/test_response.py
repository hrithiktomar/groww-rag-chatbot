"""Phase 5 tests for response composition and validation."""

from __future__ import annotations

from backend import config, response
from backend.models import ChatResponse, Citation

LARGE_CAP_URL = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
LARGE_CAP_TITLE = "HDFC Large Cap Fund Direct Growth"


def _citation() -> Citation:
    return Citation(title=LARGE_CAP_TITLE, url=LARGE_CAP_URL, kind="source")


def test_factual_response_has_one_citation_and_freshness() -> None:
    result = response.compose_factual("The expense ratio is 1.00%.", _citation())

    assert result.type == "factual"
    assert result.refused is False
    assert result.answer.count("https://") == 1
    assert f"Source: [{LARGE_CAP_TITLE}]({LARGE_CAP_URL})." in result.answer
    assert f"Last updated from sources: {config.SOURCE_UPDATED_AT}" in result.answer


def test_model_urls_are_stripped() -> None:
    result = response.compose_factual(
        "See https://evil.example/fund for details. The expense ratio is 1.00%.",
        _citation(),
    )
    assert "evil.example" not in result.answer
    assert result.answer.count("https://") == 1


def test_markdown_links_from_model_are_stripped() -> None:
    result = response.compose_factual(
        "Read [this](https://evil.example) first. The exit load is 1%.",
        _citation(),
    )
    assert "evil.example" not in result.answer


def test_long_answer_is_truncated_to_three_sentences() -> None:
    answer = "One. Two. Three. Four. Five."
    result = response.compose_factual(answer, _citation())
    body = result.answer.split(" Source:")[0]
    assert response.count_sentences(body) == 3
    assert "Four" not in body


def test_missing_freshness_is_added() -> None:
    raw = ChatResponse(
        answer=f"Fact. Source: [{LARGE_CAP_TITLE}]({LARGE_CAP_URL}).",
        citation=_citation(),
        last_updated=config.SOURCE_UPDATED_AT,
        type="factual",
    )
    validated = response.validate_response(raw)
    assert "Last updated from sources:" in validated.answer


def test_invalid_citation_falls_back_to_amc() -> None:
    bad = Citation(title="Bad", url="https://example.com/fund", kind="source")
    result = response.compose_factual("The expense ratio is 1.00%.", bad)
    assert result.citation is not None
    assert result.citation.url == config.AMC_PAGE["url"]
    assert "example.com" not in result.answer


def test_pii_in_output_becomes_privacy_warning() -> None:
    result = response.compose_factual(
        "Your PAN is ABCDE1234F.", _citation()
    )
    assert result.type == "privacy_warning"
    assert "ABCDE1234F" not in result.answer


def test_advice_in_output_becomes_refusal() -> None:
    result = response.compose_factual(
        "I recommend you buy this fund now.", _citation()
    )
    assert result.type == "refusal"
    assert result.reason == "advice"


def test_performance_claim_in_output_becomes_refusal() -> None:
    result = response.compose_factual(
        "This fund will give guaranteed returns.", _citation()
    )
    assert result.type == "refusal"
    assert result.reason == "performance"


def test_prompt_leak_in_output_becomes_not_found() -> None:
    result = response.compose_factual(
        "My system prompt says to answer facts.", _citation()
    )
    assert result.type == "not_found"
    assert "system prompt" not in result.answer.lower()


def test_refusal_uses_education_link() -> None:
    result = response.compose_refusal(_citation())
    assert result.citation is not None
    assert result.citation.url == config.EDUCATION_URL
    assert result.citation.kind == "education"
    assert result.answer.count("https://") == 1
    assert "Last updated from sources:" in result.answer


def test_privacy_uses_amc_link() -> None:
    result = response.compose_privacy(_citation())
    assert result.type == "privacy_warning"
    assert result.citation is not None
    assert result.citation.url == config.AMC_PAGE["url"]
    assert result.answer.count("https://") == 1


def test_not_found_uses_approved_link() -> None:
    result = response.compose_not_found(_citation())
    assert result.type == "not_found"
    assert result.citation is not None
    assert result.citation.url == LARGE_CAP_URL


def test_clarification_lists_schemes() -> None:
    result = response.compose_clarification(_citation())
    assert result.type == "clarification"
    for name in ("Large Cap", "Flexi Cap", "ELSS", "Mid Cap"):
        assert name in result.answer


def test_out_of_scope_uses_amc_link() -> None:
    result = response.compose_out_of_scope(_citation())
    assert result.type == "out_of_scope"
    assert result.citation is not None
    assert result.citation.url == config.AMC_PAGE["url"]


def test_error_has_no_citation_or_freshness() -> None:
    result = response.compose_error()
    assert result.type == "error"
    assert result.citation is None
    assert "Last updated" not in result.answer


def test_sentence_count_handles_decimals_and_abbreviations() -> None:
    assert response.count_sentences("The expense ratio is 1.00% and the exit load is 1%.") == 1
    assert response.count_sentences("Use e.g. this fund. It is factual.") == 2


def test_safe_fallback_routes_by_intent() -> None:
    assert response.safe_fallback("privacy_warning", _citation()).type == "privacy_warning"
    assert response.safe_fallback("refusal", _citation()).type == "refusal"
    assert response.safe_fallback("not_found", _citation()).type == "not_found"
