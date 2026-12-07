"""Serverless embedding backend.

Runs the same ``all-MiniLM-L6-v2`` model as local ingestion, but through ONNX
Runtime instead of PyTorch. The ONNX graph, tokenizer, and mean-pooling match
``sentence-transformers`` out of the box (cosine parity above 0.9999), while the
download and memory cost stay small enough for Vercel Functions.

Heavy imports are lazy so health checks and tests that never embed stay cheap.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from . import config

MAX_SEQUENCE_LENGTH = 256
_SESSION = None
_TOKENIZER = None
_INDEX: dict[str, Any] | None = None
_LOCK = threading.Lock()


def model_files() -> tuple[Path, Path]:
    """Return the ONNX graph and tokenizer paths."""
    return (
        config.MODEL_DIR / "model.onnx",
        config.MODEL_DIR / "tokenizer.json",
    )


def is_available() -> bool:
    """True when both model files are present."""
    model_path, tokenizer_path = model_files()
    return model_path.is_file() and tokenizer_path.is_file()


def _load_model():
    global _SESSION, _TOKENIZER
    if _SESSION is not None and _TOKENIZER is not None:
        return _SESSION, _TOKENIZER

    with _LOCK:
        if _SESSION is not None and _TOKENIZER is not None:
            return _SESSION, _TOKENIZER

        import onnxruntime as ort
        from tokenizers import Tokenizer

        model_path, tokenizer_path = model_files()
        tokenizer = Tokenizer.from_file(str(tokenizer_path))
        tokenizer.enable_truncation(max_length=MAX_SEQUENCE_LENGTH)
        tokenizer.enable_padding()

        session = ort.InferenceSession(
            str(model_path), providers=["CPUExecutionProvider"]
        )
        _TOKENIZER = tokenizer
        _SESSION = session
        return _SESSION, _TOKENIZER


def reset_cache() -> None:
    """Drop cached model and index handles. Used by tests."""
    global _SESSION, _TOKENIZER, _INDEX
    with _LOCK:
        _SESSION = None
        _TOKENIZER = None
        _INDEX = None


def embed_texts(texts: list[str]) -> Any:
    """Return L2-normalized embeddings for ``texts`` as a NumPy array."""
    import numpy as np

    if not texts:
        return np.zeros((0, config.EMBEDDING_DIM), dtype=np.float32)

    session, tokenizer = _load_model()
    encodings = tokenizer.encode_batch(texts)
    input_ids = np.array([item.ids for item in encodings], dtype=np.int64)
    attention_mask = np.array(
        [item.attention_mask for item in encodings], dtype=np.int64
    )
    token_type_ids = np.array(
        [item.type_ids for item in encodings], dtype=np.int64
    )

    feeds = {
        session.get_inputs()[0].name: input_ids,
        session.get_inputs()[1].name: attention_mask,
        session.get_inputs()[2].name: token_type_ids,
    }
    last_hidden_state = session.run(None, feeds)[0]

    mask = attention_mask[..., None].astype(np.float32)
    summed = (last_hidden_state * mask).sum(axis=1)
    counts = np.clip(mask.sum(axis=1), 1e-9, None)
    embeddings = summed / counts
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    return (embeddings / np.clip(norms, 1e-9, None)).astype(np.float32)


def embed_query(text: str) -> Any:
    """Embed one query string."""
    return embed_texts([text])[0]


def load_index(path: Path | None = None) -> dict[str, Any]:
    """Load and validate the precomputed static index."""
    global _INDEX
    if _INDEX is not None and path is None:
        return _INDEX

    index_path = path or config.STATIC_INDEX_FILE
    data = json.loads(index_path.read_text(encoding="utf-8"))
    if int(data.get("embedding_dim", 0)) != config.EMBEDDING_DIM:
        raise ValueError("Static index embedding dimension does not match config")
    if not data.get("chunks"):
        raise ValueError("Static index contains no chunks")

    if path is None:
        with _LOCK:
            _INDEX = data
    return data
