"""Build the portable static index used by the Vercel deployment.

The local pipeline keeps ChromaDB + sentence-transformers. Vercel cannot fit
PyTorch, so the deployable build stores the same chunk text, metadata, and
384-dimensional ``all-MiniLM-L6-v2`` vectors in one JSON file. Retrieval then
uses cosine similarity over those vectors with the ONNX encoder.

Usage (PowerShell):

    python -m ingestion.static_index
    python -m ingestion.static_index --verify
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any

from backend import config, guardrails
from backend.static_embedder import embed_texts, is_available

SCHEMA_VERSION = 1
_CHUNK_FIELDS = (
    "chunk_id",
    "doc_id",
    "source_url",
    "page_title",
    "page_type",
    "scheme_name",
    "category",
    "chunk_index",
    "text",
)


def _load_chunks() -> list[dict[str, Any]]:
    if not config.CHUNKS_FILE.exists():
        raise FileNotFoundError(
            f"Chunk file not found: {config.CHUNKS_FILE}. Run `--stage chunk` first."
        )
    return [
        json.loads(line)
        for line in config.CHUNKS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def build_index() -> dict[str, Any]:
    """Embed every chunk with ONNX and write ``data/static_index.json``."""
    if not is_available():
        raise FileNotFoundError(
            "ONNX model files are missing. Run `python -m ingestion.fetch_model`."
        )

    chunks = _load_chunks()
    if not chunks:
        raise ValueError("No chunks found; run `--stage chunk` first")

    vectors = embed_texts([chunk["text"] for chunk in chunks])
    records: list[dict[str, Any]] = []
    for chunk, vector in zip(chunks, vectors):
        record = {field: chunk.get(field, "") for field in _CHUNK_FIELDS}
        record["embedding"] = [round(float(value), 6) for value in vector]
        records.append(record)

    index = {
        "schema_version": SCHEMA_VERSION,
        "embedding_model": config.EMBEDDING_MODEL,
        "embedding_dim": config.EMBEDDING_DIM,
        "chunk_count": len(records),
        "source_updated_at": config.SOURCE_UPDATED_AT,
        "built_at": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "chunks": records,
    }
    config.STATIC_INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.STATIC_INDEX_FILE.write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return index


def verify_index() -> dict[str, Any]:
    """Validate the static index against the chunk file and allowlists."""
    if not config.STATIC_INDEX_FILE.exists():
        raise FileNotFoundError(
            f"Static index not found: {config.STATIC_INDEX_FILE}"
        )

    index = json.loads(config.STATIC_INDEX_FILE.read_text(encoding="utf-8"))
    if index.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Static index schema version does not match")
    if index.get("embedding_model") != config.EMBEDDING_MODEL:
        raise ValueError("Static index embedding model does not match config")
    if int(index.get("embedding_dim", 0)) != config.EMBEDDING_DIM:
        raise ValueError("Static index embedding dimension does not match config")

    chunks = _load_chunks()
    records = index.get("chunks") or []
    if len(records) != len(chunks):
        raise ValueError(
            f"Static index has {len(records)} chunks; expected {len(chunks)}"
        )
    if int(index.get("chunk_count", 0)) != len(records):
        raise ValueError("Static index chunk_count does not match its records")

    chunk_ids = {chunk["chunk_id"] for chunk in chunks}
    for record in records:
        if record["chunk_id"] not in chunk_ids:
            raise ValueError(f"Unknown chunk id in static index: {record['chunk_id']}")
        if record["source_url"] not in config.APPROVED_URLS:
            raise ValueError(f"Unapproved URL in static index: {record['source_url']}")
        if len(record["embedding"]) != config.EMBEDDING_DIM:
            raise ValueError(f"Wrong vector length for {record['chunk_id']}")
        if guardrails.detect_pii(record["text"]):
            raise ValueError(f"PII detected in static index: {record['chunk_id']}")

    return {
        "chunk_count": len(records),
        "embedding_dim": index["embedding_dim"],
        "embedding_model": index["embedding_model"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the portable static index.")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.verify:
            summary = verify_index()
            print(
                f"Static index ok: {summary['chunk_count']} chunks, "
                f"dim {summary['embedding_dim']}, model {summary['embedding_model']}"
            )
        else:
            index = build_index()
            print(
                f"Wrote {index['chunk_count']} chunks to {config.STATIC_INDEX_FILE}"
            )
            print(
                f"Embedding model: {index['embedding_model']} "
                f"(dim {index['embedding_dim']})"
            )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
