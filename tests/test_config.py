"""Phase 0 smoke tests: configuration, models, and static endpoints."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.main import app
from backend.models import ChatRequest, ChatResponse, Citation


def test_exactly_five_approved_urls() -> None:
    assert len(config.SOURCE_PAGES) == 5
    assert len(config.APPROVED_URLS) == 5


def test_every_source_is_https_groww() -> None:
    for url in config.APPROVED_URLS:
        assert url.startswith("https://groww.in/")


def test_source_doc_ids_are_unique() -> None:
    doc_ids = [page["doc_id"] for page in config.SOURCE_PAGES]
    assert len(doc_ids) == len(set(doc_ids))


def test_four_schemes_and_one_amc_page() -> None:
    page_types = [page["page_type"] for page in config.SOURCE_PAGES]
    assert page_types.count("amc") == 1
    assert page_types.count("scheme") == 4
    assert len(config.SCHEME_NAMES) == 4


def test_education_url_is_https() -> None:
    assert config.EDUCATION_URL.startswith("https://")
    assert config.is_education_url(config.EDUCATION_URL)


def test_citation_allowlist_covers_sources_and_education() -> None:
    for url in config.APPROVED_URLS:
        assert config.is_allowed_citation_url(url)
    assert config.is_allowed_citation_url(config.EDUCATION_URL)
    assert not config.is_allowed_citation_url("https://example.com/fund")


def test_chunk_overlap_is_less_than_chunk_size() -> None:
    assert 0 <= config.CHUNK_OVERLAP < config.CHUNK_SIZE


def test_retrieval_settings_are_sane() -> None:
    assert 1 <= config.TOP_K <= 10
    assert 0.0 <= config.MIN_RELEVANCE <= 1.0
    assert config.MAX_CONTEXT_CHARS > 0
    assert config.MAX_DISTANCE == pytest.approx(1.0 - config.MIN_RELEVANCE)


def test_source_updated_at_is_a_date() -> None:
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", config.SOURCE_UPDATED_AT)


def test_exactly_three_examples() -> None:
    assert len(config.EXAMPLES) == 3
    assert all(question.endswith("?") for question in config.EXAMPLES)


def test_validate_config_is_clean() -> None:
    assert config.validate_config() == []


def test_chat_request_rejects_empty_message() -> None:
    with pytest.raises(ValueError):
        ChatRequest(message="   ")


def test_chat_request_rejects_oversized_message() -> None:
    with pytest.raises(ValueError):
        ChatRequest(message="a" * (config.MAX_MESSAGE_LENGTH + 1))


def test_chat_request_strips_whitespace() -> None:
    request = ChatRequest(message="  What is the exit load?  ")
    assert request.message == "What is the exit load?"


def test_chat_response_accepts_every_type() -> None:
    for response_type in (
        "factual",
        "refusal",
        "privacy_warning",
        "not_found",
        "out_of_scope",
        "clarification",
        "error",
    ):
        response = ChatResponse(
            answer="test",
            citation=Citation(
                title="HDFC Mutual Fund",
                url=config.AMC_PAGE["url"],
                kind="source",
            ),
            last_updated=config.SOURCE_UPDATED_AT,
            type=response_type,
        )
        assert response.type == response_type


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["source_updated_at"] == config.SOURCE_UPDATED_AT
    assert body["problems"] == []


def test_meta_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/api/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["amc"] == config.AMC_NAME
    assert len(body["schemes"]) == 4
    assert len(body["examples"]) == 3
    assert body["disclaimer"] == "Facts-only. No investment advice."
    assert body["max_message_length"] == config.MAX_MESSAGE_LENGTH
