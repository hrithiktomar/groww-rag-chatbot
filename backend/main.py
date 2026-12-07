"""FastAPI application entry point.

Exposes ``/api/chat``, ``/api/health``, ``/api/meta``, and an optional demo
retrieval endpoint. The chat path is stateless: guardrails run first, then
scheme resolution, retrieval, grounded generation, and response composition.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import (
    config,
    guardrails,
    llm_client,
    response,
    retriever,
    schemes,
    static_embedder,
)
from .models import ChatRequest, ChatResponse, HealthResponse, MetaResponse

logger = logging.getLogger("groww_faq")


class APIError(Exception):
    """An error that maps to the documented ``{"error": ...}`` body."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass
class ChatOutcome:
    """A composed answer plus the safe metadata we log."""

    response: ChatResponse
    intent: str
    doc_id: str | None = None
    top_score: float = 0.0


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    problems = config.validate_config()
    if problems:
        for problem in problems:
            logger.warning("config: %s", problem)
    else:
        logger.info(
            "config ok: %d approved sources, model=%s",
            len(config.APPROVED_URLS),
            config.EMBEDDING_MODEL,
        )
    if not config.GROQ_API_KEY:
        logger.warning("GROQ_API_KEY is not set; generation will be unavailable")
    yield


app = FastAPI(
    title="Groww Mutual Fund FAQ Assistant",
    description=(
        "Facts-only FAQ assistant for selected HDFC Mutual Fund schemes. "
        "Answers come from five approved public Groww pages."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# --- Middleware and error handlers -----------------------------------------
@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex}"
    request.state.request_id = request_id
    started = time.perf_counter()
    try:
        result = await call_next(request)
    finally:
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "request_id=%s method=%s path=%s duration_ms=%.1f",
            request_id,
            request.method,
            request.url.path,
            elapsed_ms,
        )
    result.headers["X-Request-ID"] = request_id
    result.headers.setdefault("X-Content-Type-Options", "nosniff")
    result.headers.setdefault("X-Frame-Options", "DENY")
    result.headers.setdefault("Referrer-Policy", "no-referrer")
    result.headers.setdefault(
        "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
    )
    if request.url.path.startswith("/api/"):
        result.headers["Cache-Control"] = "no-store"
    return result


def _error_body(code: str, message: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}


@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "-")
    logger.warning(
        "request_id=%s error_code=%s status=%d", request_id, exc.code, exc.status_code
    )
    return JSONResponse(
        status_code=exc.status_code, content=_error_body(exc.code, exc.message)
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "-")
    too_long = any(error.get("type") == "string_too_long" for error in exc.errors())
    code = "MESSAGE_TOO_LONG" if too_long else "INVALID_INPUT"
    message = (
        f"Message must be at most {config.MAX_MESSAGE_LENGTH} characters."
        if too_long
        else "Request body must include a non-empty message."
    )
    logger.warning("request_id=%s error_code=%s status=422", request_id, code)
    return JSONResponse(status_code=422, content=_error_body(code, message))


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_body("NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR", str(exc.detail)),
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", "-")
    logger.exception("request_id=%s error_code=INTERNAL_ERROR", request_id)
    return JSONResponse(
        status_code=500,
        content=_error_body(
            "INTERNAL_ERROR", "Something went wrong. Please try again."
        ),
    )


# --- Chat orchestration ----------------------------------------------------
def handle_chat(message: str) -> ChatOutcome:
    """Run one stateless turn through guardrails, retrieval, and generation."""
    pii_types = guardrails.detect_pii(message)
    if pii_types:
        logger.info(
            "intent=privacy_warning pii_types=%s", ",".join(sorted(pii_types))
        )
        return ChatOutcome(response=response.compose_privacy(None), intent="privacy_warning")

    resolution = schemes.resolve_scheme(message)
    intent = guardrails.classify_intent(message, resolution)
    target_doc_id = resolution.doc_id

    if intent == "privacy_warning":
        return ChatOutcome(response=response.compose_privacy(None), intent=intent)
    if intent == "refusal":
        return ChatOutcome(response=response.compose_refusal(None), intent=intent)
    if intent == "performance":
        citation = retriever.select_citation([], target_doc_id, "performance")
        return ChatOutcome(
            response=response.compose_performance(citation),
            intent=intent,
            doc_id=target_doc_id,
        )
    if intent == "out_of_scope":
        return ChatOutcome(response=response.compose_out_of_scope(None), intent=intent)
    if intent == "clarification":
        reason = (
            "ambiguous_scheme"
            if resolution.status == "ambiguous"
            else "missing_scheme"
        )
        return ChatOutcome(
            response=response.compose_clarification(None, reason=reason), intent=intent
        )

    try:
        result = retriever.retrieve(message, target_doc_id=target_doc_id)
    except Exception as exc:  # noqa: BLE001 - mapped to a dependency error
        logger.warning("retrieval failed: %s", type(exc).__name__)
        raise APIError(
            503,
            "VECTOR_STORE_UNAVAILABLE",
            "The knowledge base is temporarily unavailable. Please try again.",
        ) from exc

    if not result.has_context:
        citation = retriever.select_citation([], target_doc_id, "not_found")
        return ChatOutcome(
            response=response.compose_not_found(citation),
            intent="not_found",
            doc_id=target_doc_id,
            top_score=result.top_score,
        )

    try:
        answer = llm_client.generate_answer(message, result.context)
    except llm_client.LLMError as exc:
        logger.warning(
            "llm_error status=%s retryable=%s", exc.status_code, exc.retryable
        )
        raise APIError(
            503,
            "LLM_UNAVAILABLE",
            "The answer service is temporarily unavailable. Please try again.",
        ) from exc

    if answer == "NOT_FOUND":
        return ChatOutcome(
            response=response.compose_not_found(result.citation),
            intent="not_found",
            doc_id=target_doc_id,
            top_score=result.top_score,
        )

    composed = response.compose_factual(answer, result.citation)
    return ChatOutcome(
        response=composed,
        intent=composed.type,
        doc_id=target_doc_id,
        top_score=result.top_score,
    )


# --- Routes ----------------------------------------------------------------
@app.get("/", include_in_schema=False)
def root():
    index = config.BASE_DIR / "frontend" / "index.html"
    if index.is_file():
        return FileResponse(index)
    return {
        "name": "Groww Mutual Fund FAQ Assistant",
        "disclaimer": config.DISCLAIMER,
        "health": "/api/health",
        "meta": "/api/meta",
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    """Answer one question. Every assistant response is HTTP 200."""
    request_id = getattr(request.state, "request_id", "-")
    started = time.perf_counter()

    try:
        message = guardrails.validate_input(payload.message)
    except ValueError as exc:
        raise APIError(422, "INVALID_INPUT", str(exc)) from exc

    try:
        outcome = handle_chat(message)
    except APIError:
        raise
    except Exception as exc:  # noqa: BLE001 - never leak stack traces
        logger.exception("request_id=%s error_code=INTERNAL_ERROR", request_id)
        raise APIError(
            500, "INTERNAL_ERROR", "Something went wrong. Please try again."
        ) from exc

    citation = outcome.response.citation
    logger.info(
        "request_id=%s response_type=%s intent=%s citation_url=%s "
        "target_doc_id=%s top_score=%.3f refused=%s latency_ms=%.1f",
        request_id,
        outcome.response.type,
        outcome.intent,
        citation.url if citation else "-",
        outcome.doc_id or "-",
        outcome.top_score,
        outcome.response.refused,
        (time.perf_counter() - started) * 1000,
    )
    return outcome.response


def _health_payload() -> tuple[HealthResponse, int]:
    problems = config.validate_config()
    vector_store = "unavailable"
    count = 0
    backend = "static" if config.USE_STATIC_INDEX else "chroma"

    if config.USE_STATIC_INDEX:
        if config.STATIC_INDEX_FILE.exists():
            try:
                index = json.loads(
                    config.STATIC_INDEX_FILE.read_text(encoding="utf-8")
                )
                count = int(
                    index.get("chunk_count") or len(index.get("chunks") or [])
                )
                vector_store = "ok" if count > 0 else "empty"
            except (OSError, ValueError, TypeError):
                vector_store = "unavailable"
        embedding_model = (
            "ok" if static_embedder.is_available() else "unavailable"
        )
    else:
        if config.BUILD_MANIFEST.exists():
            try:
                manifest = json.loads(
                    config.BUILD_MANIFEST.read_text(encoding="utf-8")
                )
                count = int(manifest.get("chunk_count") or 0)
                vector_store = "ok" if count > 0 else "empty"
            except (OSError, ValueError, TypeError):
                vector_store = "unavailable"

        embedding_model = (
            "ok"
            if importlib.util.find_spec("sentence_transformers") is not None
            else "unavailable"
        )

    llm_configured = bool(config.GROQ_API_KEY)
    healthy = (
        not problems
        and vector_store == "ok"
        and embedding_model == "ok"
    )

    payload = HealthResponse(
        status="ok" if healthy else "degraded",
        vector_store=vector_store,
        collection_count=count,
        embedding_model=embedding_model,
        llm_configured=llm_configured,
        source_updated_at=config.SOURCE_UPDATED_AT,
        problems=problems,
        retrieval_backend=backend,
    )
    return payload, (200 if healthy else 503)


@app.get("/api/health", response_model=HealthResponse)
def health(response_obj: Response) -> HealthResponse:
    """Report configuration, index, embedding, and LLM readiness."""
    payload, status_code = _health_payload()
    response_obj.status_code = status_code
    return payload


@app.get("/api/meta", response_model=MetaResponse)
def meta() -> MetaResponse:
    """Return the static UI metadata: schemes, examples, disclaimer."""
    return MetaResponse(
        amc=config.AMC_NAME,
        schemes=list(config.SCHEME_NAMES),
        examples=list(config.EXAMPLES),
        disclaimer=config.DISCLAIMER,
        disclaimer_long=config.DISCLAIMER_LONG,
        last_updated=config.SOURCE_UPDATED_AT,
        max_message_length=config.MAX_MESSAGE_LENGTH,
    )


@app.get("/api/debug/retrieval")
def debug_retrieval(q: str, request: Request) -> dict[str, Any]:
    """Demo-only retrieval inspector. Disabled unless ``DEMO_DEBUG=true``."""
    if not config.DEMO_DEBUG:
        raise APIError(404, "NOT_FOUND", "Not found.")

    resolution = schemes.resolve_scheme(q)
    result = retriever.retrieve(q, target_doc_id=resolution.doc_id)
    return {
        "resolution": resolution.status,
        "doc_id": resolution.doc_id,
        "citation": result.citation.model_dump() if result.citation else None,
        "top_score": round(result.top_score, 4),
        "chunks": [
            {
                "chunk_id": record["chunk_id"],
                "doc_id": record["doc_id"],
                "score": round(record["similarity"], 4),
            }
            for record in result.records
        ],
    }


# Serve the static UI after API routes. The directory is created in Phase 7.
_frontend_dir = config.BASE_DIR / "frontend"
if _frontend_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(_frontend_dir), html=True), name="frontend")
