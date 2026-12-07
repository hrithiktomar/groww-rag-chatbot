"""Phase 4 tests for retrieval, context assembly, and citation selection."""

from __future__ import annotations

import numpy as np
import pytest

from backend import config, retriever
from ingestion import embedder

LARGE_CAP = "hdfc-large-cap-direct-growth"
MID_CAP = "hdfc-mid-cap-direct-growth"
LARGE_CAP_URL = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
MID_CAP_URL = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"


class FakeModel:
    """Keyword -> axis mapping so cosine similarity is deterministic."""

    def encode(self, texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False):
        vectors = []
        for text in texts:
            lowered = text.lower()
            if "expense" in lowered:
                vector = [1.0, 0.0, 0.0, 0.0]
            elif "exit" in lowered:
                vector = [0.0, 1.0, 0.0, 0.0]
            elif "lock" in lowered:
                vector = [0.0, 0.0, 1.0, 0.0]
            else:
                vector = [0.0, 0.0, 0.0, 1.0]
            vectors.append(vector)
        return np.array(vectors, dtype="float32")


def _chunk(doc_id: str, url: str, title: str, index: int, text: str) -> dict:
    return {
        "chunk_id": f"{doc_id}::{index:04d}",
        "doc_id": doc_id,
        "source_url": url,
        "page_title": title,
        "page_type": "scheme",
        "scheme_name": title,
        "category": "Large Cap",
        "chunk_index": index,
        "text": text,
        "char_count": len(text),
        "ingested_at": config.SOURCE_UPDATED_AT,
    }


@pytest.fixture()
def store(tmp_path, monkeypatch):
    embedder.reset_cache()
    monkeypatch.setattr(embedder.config, "CHROMA_PATH", tmp_path / "chroma")
    monkeypatch.setattr(embedder.config, "CHROMA_COLLECTION", "test_retrieval")
    monkeypatch.setattr(embedder, "get_embedding_model", lambda: FakeModel())
    embedder.embed_chunks(
        [
            _chunk(LARGE_CAP, LARGE_CAP_URL, "HDFC Large Cap Fund Direct Growth", 0, "Expense ratio: 1.00%"),
            _chunk(LARGE_CAP, LARGE_CAP_URL, "HDFC Large Cap Fund Direct Growth", 1, "Exit load of 1% within 1 year"),
            _chunk(MID_CAP, MID_CAP_URL, "HDFC Mid Cap Fund Direct Growth", 0, "Lock-in period: None"),
            _chunk(MID_CAP, MID_CAP_URL, "HDFC Mid Cap Fund Direct Growth", 1, "Exit load for mid cap is 1%"),
        ]
    )
    yield
    embedder.reset_cache()


def test_retrieve_returns_most_similar_chunk(store) -> None:
    result = retriever.retrieve("What is the expense ratio?", top_k=4)
    assert result.records
    assert result.records[0]["doc_id"] == LARGE_CAP
    assert "Expense ratio" in result.records[0]["text"]
    assert result.top_score == pytest.approx(1.0)


def test_metadata_filter_restricts_scheme(store) -> None:
    result = retriever.retrieve("exit load", target_doc_id=MID_CAP, top_k=4)
    assert result.records
    assert all(record["doc_id"] == MID_CAP for record in result.records)


def test_top_k_is_respected(store) -> None:
    result = retriever.retrieve("exit load", top_k=1)
    assert len(result.records) == 1


def test_low_relevance_returns_no_context(store) -> None:
    result = retriever.retrieve("unrelated question about cricket", top_k=4)
    assert result.records == []
    assert result.has_context is False
    assert result.top_score == 0.0


def test_context_includes_source_labels(store) -> None:
    result = retriever.retrieve("expense ratio", top_k=1)
    assert "[Source 1]" in result.context
    assert "Title: HDFC Large Cap Fund Direct Growth" in result.context
    assert f"URL: {LARGE_CAP_URL}" in result.context
    assert "Text: Expense ratio: 1.00%" in result.context


def test_context_deduplicates_identical_text() -> None:
    records = [
        {"text": "same", "page_title": "T", "source_url": LARGE_CAP_URL, "page_type": "scheme", "category": "Large Cap"},
        {"text": "same", "page_title": "T", "source_url": LARGE_CAP_URL, "page_type": "scheme", "category": "Large Cap"},
    ]
    context = retriever.assemble_context(records)
    assert context.count("[Source") == 1


def test_context_respects_max_chars() -> None:
    records = [
        {"text": "x" * 400, "page_title": "T", "source_url": LARGE_CAP_URL, "page_type": "scheme", "category": "Large Cap"},
        {"text": "y" * 400, "page_title": "T2", "source_url": MID_CAP_URL, "page_type": "scheme", "category": "Mid Cap"},
    ]
    context = retriever.assemble_context(records, max_chars=500)
    assert "y" * 400 not in context


def test_citation_for_factual_target() -> None:
    citation = retriever.select_citation([], MID_CAP, "factual")
    assert citation.url == MID_CAP_URL
    assert citation.kind == "source"


def test_citation_for_refusal_is_education() -> None:
    citation = retriever.select_citation([], None, "refusal")
    assert citation.url == config.EDUCATION_URL
    assert citation.kind == "education"


def test_citation_for_performance_is_scheme_page() -> None:
    citation = retriever.select_citation([], MID_CAP, "performance")
    assert citation.url == MID_CAP_URL
    assert citation.kind == "source"


def test_citation_for_performance_without_target_is_amc() -> None:
    citation = retriever.select_citation([], None, "performance")
    assert citation.url == config.AMC_PAGE["url"]


def test_citation_for_privacy_is_amc() -> None:
    citation = retriever.select_citation([], None, "privacy_warning")
    assert citation.url == config.AMC_PAGE["url"]


def test_citation_for_not_found_uses_target() -> None:
    citation = retriever.select_citation([], MID_CAP, "not_found")
    assert citation.url == MID_CAP_URL


def test_citation_for_factual_without_target_uses_top_record() -> None:
    records = [{"page_title": "HDFC Large Cap Fund Direct Growth", "source_url": LARGE_CAP_URL}]
    citation = retriever.select_citation(records, None, "factual")
    assert citation.url == LARGE_CAP_URL


def test_citation_falls_back_for_unapproved_url() -> None:
    records = [{"page_title": "Bad", "source_url": "https://example.com/fund"}]
    citation = retriever.select_citation(records, None, "factual")
    assert citation.url == config.AMC_PAGE["url"]
