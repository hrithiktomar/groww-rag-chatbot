"""Phase 6 tests for the FastAPI layer.

Retrieval and the LLM are mocked so the suite never touches ChromaDB, the
embedding model, or the real Groq API.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend import config, llm_client, main, retriever
from backend.models import Citation
from backend.retriever import RetrievalResult

MID_CAP = "hdfc-mid-cap-direct-growth"
MID_CAP_URL = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"
MID_CAP_TITLE = "HDFC Mid Cap Fund Direct Growth"
LARGE_CAP = "hdfc-large-cap-direct-growth"
LARGE_CAP_URL = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
LARGE_CAP_TITLE = "HDFC Large Cap Fund Direct Growth"


def _citation() -> Citation:
    return Citation(title=MID_CAP_TITLE, url=MID_CAP_URL, kind="source")


def _retrieval() -> RetrievalResult:
    return RetrievalResult(
        query="q",
        target_doc_id=MID_CAP,
        records=[
            {
                "chunk_id": "hdfc-mid-cap-direct-growth::0000",
                "doc_id": MID_CAP,
                "source_url": MID_CAP_URL,
                "page_title": MID_CAP_TITLE,
                "page_type": "scheme",
                "scheme_name": MID_CAP_TITLE,
                "category": "Mid Cap",
                "text": "Exit load: 1% if redeemed within 1 year.",
                "similarity": 0.91,
            }
        ],
        context=(
            "[Source 1]\n"
            f"Title: {MID_CAP_TITLE}\n"
            f"URL: {MID_CAP_URL}\n"
            "Type: scheme\n"
            "Category: Mid Cap\n"
            "Text: Exit load: 1% if redeemed within 1 year."
        ),
        citation=_citation(),
        top_score=0.91,
    )


def _empty_retrieval() -> RetrievalResult:
    return RetrievalResult(query="q", target_doc_id=None, records=[], context="", top_score=0.0)


@pytest.fixture()
def client():
    with TestClient(main.app) as test_client:
        yield test_client


def test_factual_answer_has_one_citation_and_freshness(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda question, context: "The exit load is 1% if redeemed within one year.",
    )

    response = client.post(
        "/api/chat",
        json={"message": "What is the exit load for HDFC Mid Cap Fund Direct Growth?"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "factual"
    assert body["refused"] is False
    assert body["citation"]["url"] == MID_CAP_URL
    assert body["citation"]["kind"] == "source"
    assert body["answer"].count("https://") == 1
    assert "Last updated from sources: " + config.SOURCE_UPDATED_AT in body["answer"]
    assert body["last_updated"] == config.SOURCE_UPDATED_AT
    assert response.headers["X-Request-ID"].startswith("req_")


def test_model_urls_are_stripped(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda question, context: "See https://evil.example for details. The exit load is 1%.",
    )

    response = client.post(
        "/api/chat", json={"message": "Exit load for HDFC Mid Cap Fund?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert "evil.example" not in body["answer"]
    assert body["answer"].count("https://") == 1


def test_advice_refusal_uses_education_link(client, monkeypatch) -> None:
    def must_not_run(*args, **kwargs):
        raise AssertionError("retrieval must not run for advice")

    monkeypatch.setattr(retriever, "retrieve", must_not_run)

    response = client.post(
        "/api/chat", json={"message": "Should I buy HDFC Mid Cap Fund now?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "refusal"
    assert body["refused"] is True
    assert body["reason"] == "advice"
    assert body["citation"]["url"] == config.EDUCATION_URL
    assert body["citation"]["kind"] == "education"
    assert "Last updated from sources:" in body["answer"]


def test_performance_refusal_uses_scheme_page(client, monkeypatch) -> None:
    response = client.post(
        "/api/chat",
        json={"message": "What returns will HDFC Mid Cap Fund give?"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "refusal"
    assert body["reason"] == "performance"
    assert body["citation"]["url"] == MID_CAP_URL
    assert body["citation"]["kind"] == "source"


def test_privacy_warning_does_not_echo_pii(client, monkeypatch) -> None:
    def must_not_run(*args, **kwargs):
        raise AssertionError("PII must not reach retrieval or the LLM")

    monkeypatch.setattr(retriever, "retrieve", must_not_run)
    monkeypatch.setattr(llm_client, "generate_answer", must_not_run)

    response = client.post(
        "/api/chat", json={"message": "My PAN is ABCDE1234F and email is test@example.com"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "privacy_warning"
    assert body["refused"] is True
    assert body["reason"] == "pii"
    assert body["citation"]["url"] == config.AMC_PAGE["url"]
    assert "ABCDE1234F" not in body["answer"]
    assert "test@example.com" not in body["answer"]


def test_out_of_scope_uses_amc_link(client) -> None:
    response = client.post(
        "/api/chat", json={"message": "What is the expense ratio of Axis Bluechip Fund?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "out_of_scope"
    assert body["refused"] is True
    assert body["citation"]["url"] == config.AMC_PAGE["url"]


def test_missing_scheme_needs_clarification(client) -> None:
    response = client.post("/api/chat", json={"message": "What is the exit load?"})

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "clarification"
    assert body["reason"] == "missing_scheme"
    assert body["citation"]["url"] == config.AMC_PAGE["url"]
    for name in ("Large Cap", "Flexi Cap", "ELSS", "Mid Cap"):
        assert name in body["answer"]


def test_ambiguous_scheme_needs_clarification(client) -> None:
    response = client.post(
        "/api/chat",
        json={"message": "What is the expense ratio of HDFC Large Cap and HDFC Mid Cap?"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "clarification"
    assert body["reason"] == "ambiguous_scheme"


def test_not_found_uses_approved_link(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _empty_retrieval())

    response = client.post(
        "/api/chat", json={"message": "What is the exit load for HDFC Mid Cap Fund?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "not_found"
    assert body["refused"] is False
    assert body["citation"]["url"] == MID_CAP_URL
    assert "Last updated from sources:" in body["answer"]


def test_llm_not_found_token_becomes_not_found(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())
    monkeypatch.setattr(llm_client, "generate_answer", lambda q, c: "NOT_FOUND")

    response = client.post(
        "/api/chat", json={"message": "What is the exit load for HDFC Mid Cap Fund?"}
    )

    assert response.status_code == 200
    assert response.json()["type"] == "not_found"


def test_empty_message_is_422(client) -> None:
    response = client.post("/api/chat", json={"message": "   "})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_oversized_message_is_422(client) -> None:
    response = client.post(
        "/api/chat", json={"message": "a" * (config.MAX_MESSAGE_LENGTH + 1)}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "MESSAGE_TOO_LONG"


def test_missing_message_is_422(client) -> None:
    response = client.post("/api/chat", json={})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_retrieval_failure_is_503(client, monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise RuntimeError("chroma down")

    monkeypatch.setattr(retriever, "retrieve", boom)

    response = client.post(
        "/api/chat", json={"message": "What is the exit load for HDFC Mid Cap Fund?"}
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "VECTOR_STORE_UNAVAILABLE"


def test_llm_failure_is_503(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())

    def boom(question, context):
        raise llm_client.LLMError("down", retryable=True, status_code=503)

    monkeypatch.setattr(llm_client, "generate_answer", boom)

    response = client.post(
        "/api/chat", json={"message": "What is the exit load for HDFC Mid Cap Fund?"}
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "LLM_UNAVAILABLE"


def test_unexpected_failure_is_500_without_stack_trace(monkeypatch) -> None:
    monkeypatch.setattr(
        main.guardrails, "validate_input", lambda message: (_ for _ in ()).throw(RuntimeError("boom"))
    )
    with TestClient(main.app, raise_server_exceptions=False) as test_client:
        response = test_client.post("/api/chat", json={"message": "hello"})

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "boom" not in body["error"]["message"]
    assert "Traceback" not in response.text


def test_stateless_requests_do_not_share_answers(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda question, context: f"Answer for: {question}",
    )

    first = client.post("/api/chat", json={"message": "What is the exit load for HDFC Mid Cap Fund?"})
    second = client.post("/api/chat", json={"message": "What is the expense ratio for HDFC Large Cap Fund?"})

    assert first.status_code == 200
    assert second.status_code == 200
    assert "HDFC Mid Cap Fund" in first.json()["answer"]
    assert "HDFC Large Cap Fund" in second.json()["answer"]
    assert first.json()["answer"] != second.json()["answer"]


def test_raw_message_is_not_logged(client, monkeypatch, caplog) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())
    monkeypatch.setattr(llm_client, "generate_answer", lambda q, c: "The exit load is 1%.")
    token = "UNIQUESECRETTOKEN123"

    with caplog.at_level("INFO"):
        client.post(
            "/api/chat",
            json={"message": f"What is the exit load for HDFC Mid Cap Fund? {token}"},
        )

    assert token not in caplog.text


def test_health_and_meta(client) -> None:
    health = client.get("/api/health")
    assert health.status_code in {200, 503}
    assert health.json()["source_updated_at"] == config.SOURCE_UPDATED_AT

    meta = client.get("/api/meta")
    assert meta.status_code == 200
    body = meta.json()
    assert body["amc"] == config.AMC_NAME
    assert len(body["schemes"]) == 4
    assert len(body["examples"]) == 3
    assert body["disclaimer"] == "Facts-only. No investment advice."


def test_frontend_index_is_served(client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Groww Fund Facts" in response.text
    assert "Facts-only. No investment advice." in response.text
    assert "/styles.css" in response.text
    assert "/app.js" in response.text
    assert "Content-Security-Policy" in response.text


def test_static_assets_are_served(client) -> None:
    css = client.get("/styles.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]

    script = client.get("/app.js")
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]

    icon = client.get("/favicon.svg")
    assert icon.status_code == 200
    assert "image/svg" in icon.headers["content-type"]


def test_debug_retrieval_is_disabled_by_default(client, monkeypatch) -> None:
    monkeypatch.setattr(config, "DEMO_DEBUG", False)
    response = client.get("/api/debug/retrieval", params={"q": "exit load"})
    assert response.status_code == 404


def test_request_id_header_is_preserved(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _empty_retrieval())
    response = client.post(
        "/api/chat",
        json={"message": "What is the exit load for HDFC Mid Cap Fund?"},
        headers={"X-Request-ID": "req_custom"},
    )
    assert response.headers["X-Request-ID"] == "req_custom"
