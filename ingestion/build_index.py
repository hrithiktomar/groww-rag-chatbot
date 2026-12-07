"""Index build CLI.

Usage (PowerShell):

    python -m ingestion.build_index --stage load
    python -m ingestion.build_index --stage chunk
    python -m ingestion.build_index --stage embed
    python -m ingestion.build_index --stage static
    python -m ingestion.build_index --stage all
    python -m ingestion.build_index --verify

Phase 0 ships the CLI skeleton and configuration validation. Each stage is
wired in its own phase: Loading (Phase 1), Chunking (Phase 2), Embedding
(Phase 3).
"""

from __future__ import annotations

import argparse
import sys

from backend import config

STAGES = ("load", "chunk", "embed", "static", "all")

_PHASE_BY_STAGE = {
    "load": 1,
    "chunk": 2,
    "embed": 3,
    "static": 3,
    "all": 3,
}


def verify() -> int:
    """Check configuration and report which artifacts exist."""
    problems = config.validate_config()
    if problems:
        print("Configuration problems:")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print("Configuration: ok")
    print(f"  Approved sources : {len(config.APPROVED_URLS)}")
    print(f"  Embedding model  : {config.EMBEDDING_MODEL}")
    print(f"  Collection       : {config.CHROMA_COLLECTION}")
    print(f"  Source date      : {config.SOURCE_UPDATED_AT}")

    artifacts = {
        "raw documents": config.RAW_DIR,
        "chunks file": config.CHUNKS_FILE,
        "chroma store": config.CHROMA_PATH,
        "build manifest": config.BUILD_MANIFEST,
        "static index": config.STATIC_INDEX_FILE,
        "onnx model": config.MODEL_DIR / "model.onnx",
    }
    print("Artifacts:")
    for name, path in artifacts.items():
        print(f"  {name:15s}: {'present' if path.exists() else 'missing'} ({path})")
    return 0


def _run_static() -> int:
    from . import static_index

    index = static_index.build_index()
    print(
        f"Static index: {index['chunk_count']} chunks, "
        f"dim {index['embedding_dim']}, model {index['embedding_model']}"
    )
    print(f"Path: {config.STATIC_INDEX_FILE}")
    return 0


def run_stage(stage: str) -> int:
    if stage == "load":
        from . import loader

        documents, report = loader.run()
        print(f"Loaded {len(documents)} of {len(config.SOURCE_PAGES)} documents.")
        for document in documents:
            print(
                f"  {document['doc_id']:34s} {len(document['text']):6d} chars  "
                f"{document['source_url']}"
            )
        if report["failed"]:
            print("Failures:")
            for failure in report["failed"]:
                print(f"  {failure['doc_id']}: {failure['error']}")
        return 0

    if stage == "chunk":
        from . import chunker

        chunks = chunker.run()
        print(f"Wrote {len(chunks)} chunks to {config.CHUNKS_FILE}.")
        for document in config.SOURCE_PAGES:
            count = sum(1 for chunk in chunks if chunk["doc_id"] == document["doc_id"])
            print(f"  {document['doc_id']:34s} {count:3d} chunks")
        return 0

    if stage in {"embed", "all"}:
        if stage == "all":
            from . import chunker, loader

            documents, report = loader.run()
            print(f"Loaded {len(documents)} documents.")
            chunks = chunker.run()
            print(f"Wrote {len(chunks)} chunks.")
        from . import embedder

        manifest = embedder.run()
        print(
            f"Collection {manifest['collection']}: {manifest['chunk_count']} chunks, "
            f"dim {manifest['embedding_dim']}, model {manifest['embedding_model']}"
        )
        print(f"Manifest: {config.BUILD_MANIFEST}")
        if stage == "all":
            return _run_static()
        return 0

    if stage == "static":
        return _run_static()

    print(
        f"Stage '{stage}' is not implemented yet; it arrives in Phase "
        f"{_PHASE_BY_STAGE[stage]}."
    )
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the HDFC Mutual Fund FAQ vector index."
    )
    parser.add_argument("--stage", choices=STAGES, default="all")
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify configuration and report artifact status.",
    )
    args = parser.parse_args(argv)

    if args.verify:
        return verify()
    return run_stage(args.stage)


if __name__ == "__main__":
    sys.exit(main())
