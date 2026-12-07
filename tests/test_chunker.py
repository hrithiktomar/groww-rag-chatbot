"""Phase 2 tests for the Chunking stage."""

from __future__ import annotations

import json

from backend import config
from ingestion import chunker


def _document(text: str, doc_id: str = "hdfc-test-direct-growth") -> dict:
    return {
        "doc_id": doc_id,
        "source_url": "https://groww.in/mutual-funds/hdfc-test-fund-direct-growth",
        "page_title": "HDFC Test Fund Direct Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC Test Fund Direct Growth",
        "category": "Large Cap",
        "text": text,
        "ingested_at": config.SOURCE_UPDATED_AT,
    }


def _long_text(repeat: int = 40) -> str:
    parts = []
    for index in range(repeat):
        parts.append(
            f"Section {index}. HDFC Test Fund Direct Growth is an equity mutual "
            "fund scheme. The expense ratio is 1.00 percent. The exit load is one "
            "percent if redeemed within one year. The minimum SIP investment is "
            "100 rupees."
        )
    return "\n\n".join(parts)


def test_chunk_document_inherits_metadata() -> None:
    document = _document("Key facts — HDFC Test Fund\nExpense ratio: 1.00%\n" + "x" * 250)
    chunks = chunker.chunk_document(document)

    assert chunks
    for chunk in chunks:
        assert chunk["doc_id"] == document["doc_id"]
        assert chunk["source_url"] == document["source_url"]
        assert chunk["page_title"] == document["page_title"]
        assert chunk["page_type"] == "scheme"
        assert chunk["scheme_name"] == document["scheme_name"]
        assert chunk["category"] == "Large Cap"
        assert chunk["ingested_at"] == config.SOURCE_UPDATED_AT


def test_chunk_ids_are_unique_and_deterministic() -> None:
    document = _document(_long_text(10))
    first = chunker.chunk_document(document)
    second = chunker.chunk_document(document)

    assert [c["chunk_id"] for c in first] == [c["chunk_id"] for c in second]
    assert len({c["chunk_id"] for c in first}) == len(first)
    assert first[0]["chunk_id"] == "hdfc-test-direct-growth::0000"


def test_chunk_size_bounds() -> None:
    chunks = chunker.chunk_document(_document(_long_text(20)))
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk["char_count"] == len(chunk["text"])
        assert chunk["char_count"] <= config.CHUNK_SIZE


def test_long_text_produces_multiple_chunks() -> None:
    chunks = chunker.chunk_document(_document(_long_text(20)))
    assert len(chunks) > 3


def test_duplicate_sections_are_removed() -> None:
    paragraph = "The expense ratio is 1.00 percent. " * 6
    document = _document(f"{paragraph}\n\n{paragraph}\n\n{paragraph}")
    chunks = chunker.chunk_document(document)
    assert len(chunks) == 1


def test_small_fragment_merges_into_neighbour() -> None:
    tiny = "Tiny note."
    large = "Expense ratio: 1.00%. " * 20
    chunks = chunker.chunk_document(_document(f"{tiny}\n\n{large}"))
    assert all(chunk["char_count"] >= config.MIN_CHUNK_SIZE for chunk in chunks)


def test_empty_text_returns_no_chunks() -> None:
    assert chunker.chunk_document(_document("   ")) == []


def test_save_and_load_chunks(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(chunker.config, "CHUNKS_DIR", tmp_path)
    monkeypatch.setattr(chunker.config, "CHUNKS_FILE", tmp_path / "chunks.jsonl")

    chunks = chunker.chunk_document(_document(_long_text(3)))
    chunker.save_chunks(chunks)
    loaded = chunker.load_chunks()

    assert loaded == chunks
    first_line = (tmp_path / "chunks.jsonl").read_text(encoding="utf-8").splitlines()[0]
    assert json.loads(first_line)["doc_id"] == "hdfc-test-direct-growth"


def test_save_chunks_rejects_empty() -> None:
    import pytest

    with pytest.raises(ValueError):
        chunker.save_chunks([])
