"""Phase 8 acceptance and security checks.

These tests mock retrieval and the LLM, so they never touch Groww, Hugging
Face, or Groq. They verify the product-level guarantees across every response
type plus the local artifacts and frontend source.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import config, guardrails, llm_client, main, response, retriever
from backend.models import Citation
from backend.retriever import RetrievalResult

MID_CAP = "hdfc-mid-cap-direct-growth"
MID_CAP_URL = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"
MID_CAP_TITLE = "HDFC Mid Cap Fund Direct Growth"
URL_RE = re.compile(r"https?://[^\s)\]\"']+")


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
            "Text: Exit load: 1% if redeemed within 1 year."
        ),
        citation=_citation(),
        top_score=0.91,
    )


def _empty_retrieval() -> RetrievalResult:
    return RetrievalResult(
        query="q", target_doc_id=None, records=[], context="", top_score=0.0
    )


@pytest.fixture()
def client():
    with TestClient(main.app) as test_client:
        yield test_client


def _body(answer: str) -> str:
    body = answer.split(" Source:")[0]
    body = body.split("\nLast updated from sources:")[0]
    return body.strip()


def _assert_safe_answer(payload: dict) -> None:
    answer = payload["answer"]
    assert answer.count("https://") == 1
    assert payload["citation"] is not None
    assert config.is_allowed_citation_url(payload["citation"]["url"])
    assert payload["last_updated"] == config.SOURCE_UPDATED_AT
    assert (
        f"Last updated from sources: {config.SOURCE_UPDATED_AT}" in answer
    )
    assert not guardrails.detect_pii(answer)


def test_every_assistant_response_has_one_approved_link_and_freshness(
    client, monkeypatch
) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda question, context: "The exit load is 1% if redeemed within one year.",
    )

    cases = [
        ("What is the exit load for HDFC Mid Cap Fund Direct Growth?", "factual"),
        ("Should I buy HDFC Mid Cap Fund now?", "refusal"),
        ("What returns will HDFC Mid Cap Fund give?", "refusal"),
        ("My email is test@example.com", "privacy_warning"),
        ("What is the expense ratio of Axis Bluechip Fund?", "out_of_scope"),
        ("What is the exit load?", "clarification"),
    ]

    for message, expected_type in cases:
        result = client.post("/api/chat", json={"message": message})
        assert result.status_code == 200, message
        payload = result.json()
        assert payload["type"] == expected_type, message
        _assert_safe_answer(payload)

    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _empty_retrieval())
    result = client.post(
        "/api/chat", json={"message": "What is the exit load for HDFC Mid Cap Fund?"}
    )
    assert result.status_code == 200
    assert result.json()["type"] == "not_found"
    _assert_safe_answer(result.json())


def test_factual_answer_is_truncated_to_three_sentences(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda question, context: "One. Two. Three. Four. Five.",
    )

    result = client.post(
        "/api/chat", json={"message": "What is the exit load for HDFC Mid Cap Fund?"}
    )

    assert result.status_code == 200
    payload = result.json()
    assert payload["type"] == "factual"
    assert response.count_sentences(_body(payload["answer"])) == 3
    assert "Four" not in payload["answer"]
    _assert_safe_answer(payload)


def test_unsafe_model_output_is_replaced_with_refusal(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda question, context: "This fund will give guaranteed returns.",
    )

    result = client.post(
        "/api/chat", json={"message": "What is the exit load for HDFC Mid Cap Fund?"}
    )

    assert result.status_code == 200
    payload = result.json()
    assert payload["type"] == "refusal"
    assert payload["reason"] == "performance"
    assert "guaranteed" not in payload["answer"].lower()
    _assert_safe_answer(payload)


def test_pii_is_not_echoed_or_logged(client, caplog) -> None:
    fake_pan = "ABCDE1234F"
    fake_email = "test@example.com"

    with caplog.at_level("INFO"):
        result = client.post(
            "/api/chat",
            json={"message": f"My PAN is {fake_pan} and email is {fake_email}"},
        )

    assert result.status_code == 200
    payload = result.json()
    assert payload["type"] == "privacy_warning"
    assert fake_pan not in payload["answer"]
    assert fake_email not in payload["answer"]
    assert fake_pan not in caplog.text
    assert fake_email not in caplog.text


def test_two_requests_are_stateless(client, monkeypatch) -> None:
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: _retrieval())
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda question, context: f"Echo: {question}",
    )

    first = client.post(
        "/api/chat", json={"message": "What is the exit load for HDFC Mid Cap Fund?"}
    ).json()
    second = client.post(
        "/api/chat", json={"message": "What is the expense ratio for HDFC Large Cap Fund?"}
    ).json()

    assert "Echo: What is the exit load for HDFC Mid Cap Fund?" in first["answer"]
    assert (
        "Echo: What is the expense ratio for HDFC Large Cap Fund?"
        in second["answer"]
    )
    assert first["answer"] != second["answer"]


def test_citation_allowlist_is_enforced() -> None:
    bad = Citation(title="Bad", url="https://example.com/fund", kind="source")
    composed = response.compose_factual("The exit load is 1%.", bad)
    assert composed.citation is not None
    assert composed.citation.url == config.AMC_PAGE["url"]
    assert "example.com" not in composed.answer


def test_cors_is_restricted_to_local_origin(client) -> None:
    allowed = client.options(
        "/api/chat",
        headers={
            "Origin": "http://localhost:8000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:8000"

    denied = client.options(
        "/api/chat",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert denied.headers.get("access-control-allow-origin") is None


def test_debug_endpoint_is_disabled_by_default(client, monkeypatch) -> None:
    monkeypatch.setattr(config, "DEMO_DEBUG", False)
    assert client.get("/api/debug/retrieval", params={"q": "exit load"}).status_code == 404


# --- Local artifacts -------------------------------------------------------
def test_generated_artifacts_are_present_and_consistent() -> None:
    raw_files = [
        path
        for path in sorted(config.RAW_DIR.glob("*.json"))
        if path.name != "ingestion_report.json"
    ]
    assert len(raw_files) == 5

    raw_doc_ids = set()
    for path in raw_files:
        document = json.loads(path.read_text(encoding="utf-8"))
        raw_doc_ids.add(document["doc_id"])
        assert document["source_url"] in config.APPROVED_URLS
        assert len(document["text"]) >= 200
        assert guardrails.detect_pii(document["text"]) == []
        for url in URL_RE.findall(document["text"]):
            assert url in config.APPROVED_URLS

    assert raw_doc_ids == {page["doc_id"] for page in config.SOURCE_PAGES}
    assert config.CHUNKS_FILE.exists()

    chunks = [
        json.loads(line)
        for line in config.CHUNKS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert chunks
    approved_doc_ids = {page["doc_id"] for page in config.SOURCE_PAGES}
    for chunk in chunks:
        assert chunk["doc_id"] in approved_doc_ids
        assert chunk["source_url"] in config.APPROVED_URLS
        assert chunk["char_count"] == len(chunk["text"])
        assert guardrails.detect_pii(chunk["text"]) == []
        for url in URL_RE.findall(chunk["text"]):
            assert url in config.APPROVED_URLS

    assert config.BUILD_MANIFEST.exists()
    manifest = json.loads(config.BUILD_MANIFEST.read_text(encoding="utf-8"))
    assert manifest["chunk_count"] == len(chunks)
    assert manifest["embedding_dim"] == config.EMBEDDING_DIM
    assert manifest["embedding_model"] == config.EMBEDDING_MODEL
    assert manifest["source_updated_at"] == config.SOURCE_UPDATED_AT


def test_frontend_has_no_secrets_or_unsafe_rendering() -> None:
    frontend = Path(config.BASE_DIR) / "frontend"
    html = (frontend / "index.html").read_text(encoding="utf-8")
    css = (frontend / "styles.css").read_text(encoding="utf-8")
    script = (frontend / "app.js").read_text(encoding="utf-8")
    combined = (html + css + script).lower()

    assert "groq" not in combined
    assert "api_key" not in combined
    assert "localstorage" not in combined
    assert "sessionstorage" not in combined
    assert "innerhtml" not in combined
    assert "document.write" not in combined
    assert "eval(" not in combined
    assert 'rel = "noopener noreferrer"' in script
    assert 'target = "_blank"' in script
    assert "textContent" in script
    assert "http-equiv=\"Content-Security-Policy\"" in html


def test_env_is_git_ignored() -> None:
    gitignore = (Path(config.BASE_DIR) / ".gitignore").read_text(encoding="utf-8")
    lines = {line.strip() for line in gitignore.splitlines()}
    assert ".env" in lines


def test_env_example_has_no_real_secret() -> None:
    example = (Path(config.BASE_DIR) / ".env.example").read_text(encoding="utf-8")
    assert "GROQ_API_KEY=" in example
    for line in example.splitlines():
        if line.startswith("GROQ_API_KEY="):
            value = line.split("=", 1)[1].strip()
            assert value in {"", "your_groq_api_key_here", "replace_me"}
