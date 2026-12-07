"""Stage 4 — Retrieval.

Given a user question, embed it with the same model used for ingestion, retrieve
the most relevant approved chunks, assemble a grounded context, and select
exactly one approved citation.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from . import config
from .models import Citation
from .schemes import AMC_DOC_ID

logger = logging.getLogger("groww_faq.retriever")


@dataclass
class RetrievalResult:
    """Chunks, context, and citation for one query."""

    query: str
    target_doc_id: str | None
    records: list[dict[str, Any]] = field(default_factory=list)
    context: str = ""
    citation: Citation | None = None
    top_score: float = 0.0

    @property
    def has_context(self) -> bool:
        return bool(self.records) and bool(self.context)


def _embed_query(query: str) -> list[float]:
    from ingestion import embedder

    model = embedder.get_embedding_model()
    vector = model.encode(
        [query], normalize_embeddings=True, show_progress_bar=False
    )[0]
    return vector.tolist()


def _chroma_records(
    query: str, target_doc_id: str | None, top_k: int
) -> list[dict[str, Any]]:
    from ingestion import embedder

    collection = embedder.get_chroma_collection()

    kwargs: dict[str, Any] = {
        "query_embeddings": [_embed_query(query)],
        "n_results": top_k,
        "include": ["documents", "metadatas", "distances"],
    }
    if target_doc_id:
        kwargs["where"] = {"doc_id": target_doc_id}

    raw = collection.query(**kwargs)

    ids = (raw.get("ids") or [[]])[0]
    documents = (raw.get("documents") or [[]])[0]
    metadatas = (raw.get("metadatas") or [[]])[0]
    distances = (raw.get("distances") or [[]])[0]

    records: list[dict[str, Any]] = []
    for chunk_id, document, metadata, distance in zip(
        ids, documents, metadatas, distances
    ):
        similarity = 1.0 - float(distance)
        if similarity < config.MIN_RELEVANCE:
            continue
        records.append(
            {
                "chunk_id": chunk_id,
                "doc_id": metadata.get("doc_id", ""),
                "source_url": metadata.get("source_url", ""),
                "page_title": metadata.get("page_title", ""),
                "page_type": metadata.get("page_type", ""),
                "scheme_name": metadata.get("scheme_name", ""),
                "category": metadata.get("category", ""),
                "text": document,
                "similarity": similarity,
            }
        )
    return records


def _static_records(
    query: str, target_doc_id: str | None, top_k: int
) -> list[dict[str, Any]]:
    import numpy as np

    from . import static_embedder

    index = static_embedder.load_index()
    query_vector = static_embedder.embed_query(query)

    records: list[dict[str, Any]] = []
    for chunk in index["chunks"]:
        if target_doc_id and chunk["doc_id"] != target_doc_id:
            continue
        vector = np.asarray(chunk["embedding"], dtype=np.float32)
        similarity = float(np.dot(query_vector, vector))
        if similarity < config.MIN_RELEVANCE:
            continue
        records.append(
            {
                "chunk_id": chunk["chunk_id"],
                "doc_id": chunk["doc_id"],
                "source_url": chunk["source_url"],
                "page_title": chunk["page_title"],
                "page_type": chunk["page_type"],
                "scheme_name": chunk.get("scheme_name", ""),
                "category": chunk.get("category", ""),
                "text": chunk["text"],
                "similarity": similarity,
            }
        )

    records.sort(key=lambda record: record["similarity"], reverse=True)
    return records[:top_k]


def _finish(
    query: str,
    target_doc_id: str | None,
    records: list[dict[str, Any]],
    backend: str,
) -> RetrievalResult:
    result = RetrievalResult(
        query=query,
        target_doc_id=target_doc_id,
        records=records,
        top_score=records[0]["similarity"] if records else 0.0,
    )
    result.context = assemble_context(records)
    result.citation = select_citation(records, target_doc_id, "factual")

    logger.info(
        "retrieval backend=%s target=%s chunks=%d top=%.3f citation=%s",
        backend,
        target_doc_id,
        len(records),
        result.top_score,
        result.citation.url if result.citation else None,
    )
    return result


def retrieve(
    query: str,
    target_doc_id: str | None = None,
    top_k: int | None = None,
) -> RetrievalResult:
    """Retrieve relevant chunks for ``query`` from Chroma or the static index."""
    top_k = top_k or config.TOP_K
    if config.USE_STATIC_INDEX:
        records = _static_records(query, target_doc_id, top_k)
        return _finish(query, target_doc_id, records, "static")

    records = _chroma_records(query, target_doc_id, top_k)
    records.sort(key=lambda record: record["similarity"], reverse=True)
    return _finish(query, target_doc_id, records, "chroma")


def assemble_context(
    records: list[dict[str, Any]], max_chars: int | None = None
) -> str:
    """Format records as a delimited context, stopping at ``max_chars``."""
    max_chars = max_chars or config.MAX_CONTEXT_CHARS
    blocks: list[str] = []
    seen: set[str] = set()
    total = 0

    for index, record in enumerate(records, start=1):
        key = " ".join(record["text"].split()).lower()
        if key in seen:
            continue
        seen.add(key)

        block = (
            f"[Source {index}]\n"
            f"Title: {record['page_title']}\n"
            f"URL: {record['source_url']}\n"
            f"Type: {record['page_type']}\n"
            f"Category: {record['category']}\n"
            f"Text: {record['text']}"
        )
        if blocks and total + len(block) > max_chars:
            break
        blocks.append(block)
        total += len(block)

    return "\n\n".join(blocks)


def _citation(title: str, url: str) -> Citation:
    if url == config.EDUCATION_URL:
        return Citation(title=config.EDUCATION_TITLE, url=url, kind="education")
    if url in config.APPROVED_URLS:
        return Citation(title=title, url=url, kind="source")
    return Citation(
        title=config.AMC_PAGE["page_title"],
        url=config.AMC_PAGE["url"],
        kind="source",
    )


def _page_citation(doc_id: str | None) -> Citation | None:
    if not doc_id:
        return None
    page = config.get_page(doc_id)
    if not page:
        return None
    return Citation(title=page["page_title"], url=page["url"], kind="source")


def select_citation(
    records: list[dict[str, Any]],
    target_doc_id: str | None,
    intent: str,
) -> Citation:
    """Select exactly one approved citation for the response type."""
    if intent == "refusal":
        return _citation(config.EDUCATION_TITLE, config.EDUCATION_URL)

    if intent == "performance":
        return (
            _page_citation(target_doc_id)
            or _page_citation(AMC_DOC_ID)
            or _citation(config.AMC_PAGE["page_title"], config.AMC_PAGE["url"])
        )

    if intent in {"privacy_warning", "out_of_scope", "clarification"}:
        return _page_citation(AMC_DOC_ID) or _citation(
            config.AMC_PAGE["page_title"], config.AMC_PAGE["url"]
        )

    if intent == "not_found":
        return (
            _page_citation(target_doc_id)
            or _page_citation(AMC_DOC_ID)
            or _citation(config.AMC_PAGE["page_title"], config.AMC_PAGE["url"])
        )

    page_citation = _page_citation(target_doc_id)
    if page_citation:
        return page_citation

    if records:
        top = records[0]
        return _citation(top["page_title"], top["source_url"])

    return _page_citation(AMC_DOC_ID) or _citation(
        config.AMC_PAGE["page_title"], config.AMC_PAGE["url"]
    )
