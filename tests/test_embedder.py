"""Phase 3 tests for the Embedding stage.

These tests use a fake embedding model and a temporary Chroma path so they are
fast, deterministic, and never download model weights.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from ingestion import embedder

DIM = 8


class FakeModel:
    def encode(self, texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False):
        vectors = []
        for index, text in enumerate(texts):
            vector = np.zeros(DIM, dtype="float32")
            vector[index % DIM] = 1.0
            vector[(index + 1) % DIM] = 0.5
            vectors.append(vector)
        return np.vstack(vectors)


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    embedder.reset_cache()
    monkeypatch.setattr(embedder.config, "CHROMA_PATH", tmp_path / "chroma")
    monkeypatch.setattr(embedder.config, "CHROMA_COLLECTION", "test_collection")
    monkeypatch.setattr(embedder.config, "BUILD_MANIFEST", tmp_path / "chroma" / "build_manifest.json")
    monkeypatch.setattr(embedder.config, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(embedder, "get_embedding_model", lambda: FakeModel())
    yield
    embedder.reset_cache()


def _chunks(count: int = 3) -> list[dict]:
    return [
        {
            "chunk_id": f"doc::{index:04d}",
            "doc_id": "doc",
            "source_url": "https://groww.in/mutual-funds/test",
            "page_title": "Test Fund",
            "page_type": "scheme",
            "scheme_name": "Test Fund",
            "category": "Large Cap",
            "chunk_index": index,
            "text": f"Fact number {index}: expense ratio is 1.00 percent.",
            "char_count": 40,
            "ingested_at": "2026-12-06",
        }
        for index in range(count)
    ]


def test_embed_chunks_writes_records() -> None:
    written = embedder.embed_chunks(_chunks(3))
    assert written == 3
    assert embedder.get_chroma_collection().count() == 3


def test_verify_collection_checks_count_and_dimension() -> None:
    chunks = _chunks(3)
    embedder.embed_chunks(chunks)
    result = embedder.verify_collection(3, DIM)
    assert result == {"count": 3, "dimension": DIM}


def test_verify_collection_rejects_wrong_count() -> None:
    embedder.embed_chunks(_chunks(2))
    with pytest.raises(ValueError):
        embedder.verify_collection(5, DIM)


def test_embedding_is_idempotent() -> None:
    chunks = _chunks(3)
    embedder.embed_chunks(chunks)
    embedder.embed_chunks(chunks)
    assert embedder.get_chroma_collection().count() == 3


def test_metadata_contains_citation_fields() -> None:
    embedder.embed_chunks(_chunks(1))
    peek = embedder.get_chroma_collection().peek(limit=1)
    metadata = peek["metadatas"][0]
    for field in embedder.METADATA_FIELDS:
        assert field in metadata
    assert metadata["source_url"] == "https://groww.in/mutual-funds/test"


def test_collection_uses_cosine_space() -> None:
    embedder.get_chroma_collection()
    assert embedder.get_chroma_collection().metadata["hnsw:space"] == "cosine"


def test_embed_chunks_rejects_empty() -> None:
    with pytest.raises(ValueError):
        embedder.embed_chunks([])


def test_write_manifest(tmp_path) -> None:
    manifest = embedder.write_manifest(10, 384)
    assert manifest["collection"] == "test_collection"
    assert manifest["chunk_count"] == 10
    assert manifest["embedding_dim"] == 384
    assert manifest["source_updated_at"] == embedder.config.SOURCE_UPDATED_AT

    saved = json.loads((tmp_path / "chroma" / "build_manifest.json").read_text(encoding="utf-8"))
    assert saved["chunk_count"] == 10
