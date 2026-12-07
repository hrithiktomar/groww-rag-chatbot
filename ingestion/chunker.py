"""Stage 2 — Chunking.

Split normalized documents into retrieval-sized chunks that preserve facts,
labels, and source metadata. Chunking is section-aware: short sections such as
the "Key facts" block stay together, while long sections are split recursively
at line, sentence, and word boundaries.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend import config

logger = logging.getLogger("groww_faq.chunker")

SEPARATORS = ["\n\n", "\n", ". ", " ", ""]


def _splitter() -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=config.CHUNK_SIZE,
        chunk_overlap=config.CHUNK_OVERLAP,
        length_function=len,
        separators=SEPARATORS,
    )


def _split_long_text(text: str) -> list[str]:
    return [piece.strip() for piece in _splitter().split_text(text) if piece.strip()]


def _merge_small_chunks(chunks: list[str]) -> list[str]:
    """Merge fragments below MIN_CHUNK_SIZE into a neighbour when possible."""
    merged: list[str] = []
    for chunk in chunks:
        if merged and len(chunk) < config.MIN_CHUNK_SIZE:
            candidate = f"{merged[-1]}\n\n{chunk}"
            if len(candidate) <= config.CHUNK_SIZE:
                merged[-1] = candidate
                continue
        merged.append(chunk)

    # A tiny first chunk cannot merge backwards; try merging it forwards.
    if len(merged) >= 2 and len(merged[0]) < config.MIN_CHUNK_SIZE:
        candidate = f"{merged[0]}\n\n{merged[1]}"
        if len(candidate) <= config.CHUNK_SIZE:
            merged = [candidate, *merged[2:]]

    return merged


def _dedupe(chunks: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for chunk in chunks:
        key = re.sub(r"\s+", " ", chunk).strip().lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(chunk)
    return unique


def chunk_document(document: dict[str, Any]) -> list[dict[str, Any]]:
    """Split one document into metadata-tagged chunks."""
    text = (document.get("text") or "").strip()
    if not text:
        return []

    # Sections are separated by blank lines by the loader.
    blocks = [block.strip() for block in re.split(r"\n{2,}", text) if block.strip()]

    pieces: list[str] = []
    buffer = ""
    for block in blocks:
        candidate = f"{buffer}\n\n{block}".strip() if buffer else block
        if len(candidate) <= config.CHUNK_SIZE:
            buffer = candidate
            continue

        if buffer:
            pieces.extend(_split_long_text(buffer))
        if len(block) <= config.CHUNK_SIZE:
            buffer = block
        else:
            pieces.extend(_split_long_text(block))
            buffer = ""
    if buffer:
        pieces.extend(_split_long_text(buffer))

    pieces = _dedupe(_merge_small_chunks(pieces))

    chunks: list[dict[str, Any]] = []
    for index, piece in enumerate(pieces):
        chunks.append(
            {
                "chunk_id": f"{document['doc_id']}::{index:04d}",
                "doc_id": document["doc_id"],
                "source_url": document["source_url"],
                "page_title": document["page_title"],
                "page_type": document["page_type"],
                "scheme_name": document.get("scheme_name") or "",
                "category": document["category"],
                "chunk_index": index,
                "text": piece,
                "char_count": len(piece),
                "ingested_at": document["ingested_at"],
            }
        )
    return chunks


def chunk_all_documents() -> list[dict[str, Any]]:
    """Read every raw document and return all chunks in a stable order."""
    order = {page["doc_id"]: index for index, page in enumerate(config.SOURCE_PAGES)}
    documents: list[dict[str, Any]] = []

    if not config.RAW_DIR.exists():
        raise FileNotFoundError(f"Raw document directory not found: {config.RAW_DIR}")

    for path in sorted(config.RAW_DIR.glob("*.json")):
        if path.name == "ingestion_report.json":
            continue
        document = json.loads(path.read_text(encoding="utf-8"))
        documents.append(document)

    if not documents:
        raise FileNotFoundError(
            f"No raw documents in {config.RAW_DIR}; run `--stage load` first"
        )

    documents.sort(key=lambda doc: order.get(doc["doc_id"], 999))

    chunks: list[dict[str, Any]] = []
    for document in documents:
        document_chunks = chunk_document(document)
        logger.info(
            "chunked %s into %d chunks", document["doc_id"], len(document_chunks)
        )
        chunks.extend(document_chunks)
    return chunks


def save_chunks(chunks: list[dict[str, Any]]) -> None:
    """Write chunks as UTF-8 JSONL."""
    if not chunks:
        raise ValueError("Refusing to write an empty chunk set")

    config.CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    with config.CHUNKS_FILE.open("w", encoding="utf-8", newline="\n") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    logger.info("wrote %s (%d chunks)", config.CHUNKS_FILE.name, len(chunks))


def load_chunks() -> list[dict[str, Any]]:
    """Read chunks from JSONL."""
    if not config.CHUNKS_FILE.exists():
        raise FileNotFoundError(
            f"Chunk file not found: {config.CHUNKS_FILE}; run `--stage chunk` first"
        )
    with config.CHUNKS_FILE.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def run() -> list[dict[str, Any]]:
    """Chunk all raw documents, save them, and return them."""
    chunks = chunk_all_documents()
    save_chunks(chunks)
    return chunks
