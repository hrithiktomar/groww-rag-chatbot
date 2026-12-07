"""Download the ONNX ``all-MiniLM-L6-v2`` files used by the serverless build.

The files are committed to the repository so Vercel needs no network access at
runtime. Run this only when refreshing the model:

    python -m ingestion.fetch_model
    python -m ingestion.fetch_model --force
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import requests

from backend import config

BASE_URL = "https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/main"
FILES = (
    "onnx/model.onnx",
    "tokenizer.json",
    "config.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "vocab.txt",
)
EXPECTED_MODEL_SHA256 = (
    "759c3cd2b7fe7e93933ad23c4c9181b7396442a2ed746ec7c1d46192c469c46e"
)
EXPECTED_MODEL_BYTES = 90387606


def _target(remote: str) -> Path:
    name = remote.split("/")[-1]
    return config.MODEL_DIR / name


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def download(force: bool = False) -> int:
    config.MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for remote in FILES:
        target = _target(remote)
        if target.exists() and not force:
            print(f"exists  {target.relative_to(config.BASE_DIR)}")
            continue

        url = f"{BASE_URL}/{remote}?download=true"
        print(f"fetch   {remote}")
        with requests.get(url, stream=True, timeout=180) as response:
            response.raise_for_status()
            temp = target.with_suffix(target.suffix + ".part")
            with temp.open("wb") as handle:
                for block in response.iter_content(chunk_size=1024 * 1024):
                    if block:
                        handle.write(block)
            temp.replace(target)
        print(f"wrote   {target.relative_to(config.BASE_DIR)} ({target.stat().st_size} bytes)")

    model = config.MODEL_DIR / "model.onnx"
    size = model.stat().st_size
    if size != EXPECTED_MODEL_BYTES:
        print(
            f"Warning: model.onnx is {size} bytes; expected {EXPECTED_MODEL_BYTES}",
            file=sys.stderr,
        )
        return 1
    digest = _sha256(model)
    if digest != EXPECTED_MODEL_SHA256:
        print("Warning: model.onnx checksum does not match", file=sys.stderr)
        return 1
    print("Model checksum ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch the ONNX embedding model.")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        return download(force=args.force)
    except requests.RequestException as exc:
        print(f"Download failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
