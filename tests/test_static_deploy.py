"""Serverless (Vercel) build checks: static index and ONNX parity."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import config, llm_client, main, retriever
from ingestion import static_index

pytestmark = pytest.mark.skipif(
    not config.STATIC_INDEX_FILE.exists()
    or not (config.MODEL_DIR / "model.onnx").exists(),
    reason="static index or ONNX model is missing",
)


@pytest.fixture()
def static_mode(monkeypatch):
    monkeypatch.setattr(config, "USE_STATIC_INDEX", True)
    yield
    monkeypatch.undo()


def test_static_index_is_consistent() -> None:
    summary = static_index.verify_index()
    assert summary["chunk_count"] == 10
    assert summary["embedding_dim"] == 384
    assert summary["embedding_model"] == config.EMBEDDING_MODEL

    raw = json.loads(config.STATIC_INDEX_FILE.read_text(encoding="utf-8"))
    assert raw["source_updated_at"] == config.SOURCE_UPDATED_AT
    assert all(
        chunk["source_url"] in config.APPROVED_URLS for chunk in raw["chunks"]
    )
    for chunk in raw["chunks"]:
        assert len(chunk["embedding"]) == config.EMBEDDING_DIM
        norm = math.sqrt(sum(value * value for value in chunk["embedding"]))
        assert abs(norm - 1.0) < 1e-3


def test_onnx_matches_sentence_transformers() -> None:
    pytest.importorskip("sentence_transformers")
    import numpy as np
    from sentence_transformers import SentenceTransformer

    from backend.static_embedder import embed_texts

    texts = [
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        "What is the best pizza in Mumbai?",
    ]
    onnx = embed_texts(texts)
    local = SentenceTransformer(
        config.EMBEDDING_MODEL
    ).encode(texts, normalize_embeddings=True, show_progress_bar=False)
    for row_a, row_b in zip(onnx, local):
        assert float(np.dot(row_a, row_b)) > 0.999


def test_static_retrieval_finds_the_scheme_page() -> None:
    cases = [
        ("What is the expense ratio of HDFC Large Cap Fund Direct Growth?", "hdfc-large-cap-direct-growth"),
        ("What is the exit load for HDFC Mid Cap Fund Direct Growth?", "hdfc-mid-cap-direct-growth"),
        ("What is the minimum SIP for HDFC Flexi Cap Fund Direct Plan Growth?", "hdfc-flexi-cap-direct-growth"),
        ("What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?", "hdfc-elss-tax-saver-direct-growth"),
    ]
    for question, expected_doc_id in cases:
        result = retriever._static_records(question, expected_doc_id, config.TOP_K)
        assert result, question
        assert result[0]["doc_id"] == expected_doc_id
        assert result[0]["source_url"] in config.APPROVED_URLS


def test_static_retrieval_rejects_unrelated_questions() -> None:
    assert retriever._static_records("What is the best pizza in Mumbai?", None, config.TOP_K) == []
    assert retriever._static_records("How do I file my income tax return?", None, config.TOP_K) == []


def test_static_mode_api_answers_and_refuses(static_mode, monkeypatch) -> None:
    monkeypatch.setattr(
        llm_client,
        "generate_answer",
        lambda question, context: "The expense ratio is 1.00%.",
    )
    with TestClient(main.app) as client:
        health = client.get("/api/health").json()
        assert health["retrieval_backend"] == "static"
        assert health["status"] == "ok"

        factual = client.post(
            "/api/chat",
            json={"message": "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"},
        ).json()
        assert factual["type"] == "factual"
        assert factual["citation"]["url"] in config.APPROVED_URLS
        assert "Last updated from sources:" in factual["answer"]

        advice = client.post(
            "/api/chat", json={"message": "Should I buy HDFC Mid Cap Fund now?"}
        ).json()
        assert advice["type"] == "refusal"
        assert advice["citation"]["url"] == config.EDUCATION_URL


def test_static_mode_returns_not_found_without_context(static_mode, monkeypatch) -> None:
    monkeypatch.setattr(
        llm_client, "generate_answer", lambda question, context: "NOT_FOUND"
    )
    with TestClient(main.app) as client:
        response = client.post(
            "/api/chat",
            json={"message": "What is the fund manager's favorite color?"},
        ).json()
    assert response["type"] == "not_found"
    assert config.is_allowed_citation_url(response["citation"]["url"])


def test_vercel_entrypoint_exports_the_app() -> None:
    import app as entrypoint

    assert entrypoint.app is main.app


def test_vercel_bundle_stays_light() -> None:
    requirements = Path(config.BASE_DIR, "requirements.txt").read_text(
        encoding="utf-8"
    ).lower()
    for heavy in ("torch", "sentence-transformers", "chromadb"):
        assert heavy not in requirements
    assert "onnxruntime" in requirements
    assert "fastapi" in requirements

    vercel = json.loads(
        Path(config.BASE_DIR, "vercel.json").read_text(encoding="utf-8")
    )
    assert vercel["framework"] == "fastapi"
    assert vercel["functions"]["app.py"]["maxDuration"] >= 30
