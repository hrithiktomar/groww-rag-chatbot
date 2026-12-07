"""Pydantic request/response schemas for the chat API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from . import config

ResponseType = Literal[
    "factual",
    "refusal",
    "privacy_warning",
    "not_found",
    "out_of_scope",
    "clarification",
    "error",
]

CitationKind = Literal["source", "education"]


class ChatRequest(BaseModel):
    """A single, stateless user turn."""

    message: str = Field(
        ...,
        max_length=config.MAX_MESSAGE_LENGTH,
        description="User question, at most MAX_MESSAGE_LENGTH characters.",
    )
    session_id: str | None = Field(
        default=None,
        max_length=128,
        description="Optional client correlation id. Never used as memory.",
    )

    @field_validator("message")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message must not be empty")
        return cleaned


class Citation(BaseModel):
    """The single link shown with an assistant answer."""

    title: str
    url: str
    kind: CitationKind = "source"


class ChatResponse(BaseModel):
    """Response returned by ``POST /api/chat``."""

    answer: str
    citation: Citation | None = None
    last_updated: str
    refused: bool = False
    type: ResponseType
    reason: str | None = None


class HealthResponse(BaseModel):
    """Response returned by ``GET /api/health``."""

    status: Literal["ok", "degraded"]
    vector_store: str
    collection_count: int
    embedding_model: str
    llm_configured: bool
    source_updated_at: str
    problems: list[str] = Field(default_factory=list)
    retrieval_backend: str = "chroma"


class MetaResponse(BaseModel):
    """Response returned by ``GET /api/meta``."""

    amc: str
    schemes: list[str]
    examples: list[str]
    disclaimer: str
    disclaimer_long: str
    last_updated: str
    max_message_length: int
