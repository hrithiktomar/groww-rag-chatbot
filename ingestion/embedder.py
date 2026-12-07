"""Stage 3 — Embedding.

Embed every chunk with ``all-MiniLM-L6-v2`` and persist vectors, text, and
citation metadata in a local ChromaDB collection.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

import chromadb

from backend import config

logger = logging.getLogger("groww_faq.embedder")

_MODEL = None
_CLIENT = None
_COLLECTION = None

BATCH_SIZE = 32
METADATA_FIELDS = (
    "doc_id",
    "source_url",
    "page_title",
    "page_type",
    "scheme_name",
    "category",
    "chunk_index",
    "ingested_at",
)


def get_embedding_model():
    """Load and cache the sentence-transformers model."""
    global _MODEL
    if _MODEL is None:
        from sentence_transformers import SentenceTransformer

        logger.info("loading embedding model %s", config.EMBEDDING_MODEL)
        _MODEL = SentenceTransformer(config.EMBEDDING_MODEL)
    return _MODEL


def get_chroma_collection():
    """Return the persistent Chroma collection, creating it if needed."""
    global _CLIENT, _COLLECTION
    if _COLLECTION is None:
        config.CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        _CLIENT = chromadb.PersistentClient(path=str(config.CHROMA_PATH))
        _COLLECTION = _CLIENT.get_or_create_collection(
            name=config.CHROMA_COLLECTION,
            metadata={"hnsw:space": "cosine"},
        )
    return _COLLECTION


def reset_cache() -> None:
    """Drop cached handles. Used by tests and full rebuilds."""
    global _MODEL, _CLIENT, _COLLECTION
    _MODEL = None
    _CLIENT = None
    _COLLECTION = None


def _metadata(chunk: dict[str, Any]) -> dict[str, Any]:
    metadata: dict[str, Any] = {}
    for field in METADATA_FIELDS:
        value = chunk.get(field)
        if value is None:
            value = ""
        metadata[field] = value
    return metadata


def embed_chunks(chunks: list[dict[str, Any]]) -> int:
    """Embed and upsert chunks. Returns the number of records written."""
    if not chunks:
        raise ValueError("No chunks to embed; run `--stage chunk` first")

    model = get_embedding_model()
    collection = get_chroma_collection()

    texts = [chunk["text"] for chunk in chunks]
    ids = [chunk["chunk_id"] for chunk in chunks]
    metadatas = [_metadata(chunk) for chunk in chunks]

    embeddings = model.encode(
        texts,
        batch_size=BATCH_SIZE,
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    collection.upsert(
        ids=ids,
        documents=texts,
        metadatas=metadatas,
        embeddings=[vector.tolist() for vector in embeddings],
    )
    logger.info("upserted %d chunks into %s", len(chunks), config.CHROMA_COLLECTION)
    return len(chunks)


def verify_collection(expected_count: int, expected_dim: int | None = None) -> dict[str, Any]:
    """Check count, vector dimension, and metadata on the collection."""
    collection = get_chroma_collection()
    count = collection.count()
    if count != expected_count:
        raise ValueError(
            f"Collection count {count} does not match expected {expected_count}"
        )

    peek = collection.peek(limit=1)
    embeddings = peek.get("embeddings")
    if embeddings is None or len(embeddings) == 0:
        raise ValueError("Collection has no embeddings to verify")
    dimension = len(embeddings[0])
    if expected_dim is not None and dimension != expected_dim:
        raise ValueError(
            f"Embedding dimension {dimension} does not match expected {expected_dim}"
        )

    metadatas = peek.get("metadatas") or [{}]
    missing = [field for field in METADATA_FIELDS if field not in metadatas[0]]
    if missing:
        raise ValueError(f"Collection metadata is missing fields: {missing}")

    return {"count": count, "dimension": dimension}


def _document_hashes() -> dict[str, str]:
    hashes: dict[str, str] = {}
    if not config.RAW_DIR.exists():
        return hashes
    for path in sorted(config.RAW_DIR.glob("*.json")):
        if path.name == "ingestion_report.json":
            continue
        document = json.loads(path.read_text(encoding="utf-8"))
        hashes[document["doc_id"]] = document.get("content_hash", "")
    return hashes


def write_manifest(chunk_count: int, dimension: int) -> dict[str, Any]:
    manifest = {
        "collection": config.CHROMA_COLLECTION,
        "embedding_model": config.EMBEDDING_MODEL,
        "embedding_dim": dimension,
        "chunk_count": chunk_count,
        "source_updated_at": config.SOURCE_UPDATED_AT,
        "built_at": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "document_hashes": _document_hashes(),
    }
    config.CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    config.BUILD_MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest


def run() -> dict[str, Any]:
    """Embed all chunks, verify, and write the build manifest."""
    from . import chunker

    chunks = chunker.load_chunks()
    embed_chunks(chunks)
    result = verify_collection(len(chunks), config.EMBEDDING_DIM)
    manifest = write_manifest(result["count"], result["dimension"])
    logger.info(
        "collection %s ready: %d chunks, dim %d",
        config.CHROMA_COLLECTION,
        result["count"],
        result["dimension"],
    )
    return manifest


def smoke_query(text: str = "expense ratio", top_k: int = 2) -> dict[str, Any]:
    """Run a similarity query for demos and verification."""
    model = get_embedding_model()
    collection = get_chroma_collection()
    embedding = model.encode(
        [text], normalize_embeddings=True, show_progress_bar=False
    )[0]
    return collection.query(
        query_embeddings=[embedding.tolist()],
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )
