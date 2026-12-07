# Implementation Plan — Groww Mutual Fund FAQ Assistant (HDFC AMC)

| Field | Value |
|---|---|
| Document | `docs/Implementation.md` |
| Version | 1.0 |
| Status | Ready for phase-wise build |
| Date | 2026-12-06 |
| Based on | `architecture.md` v2.0 |
| Product spec | `PRD.md` v1.0 |
| Code-level reference | `implementation.md` |
| Scope | HDFC Mutual Fund, five approved public Groww pages |

> **Path note:** Project documents live in `docs/`. Generated artifacts live in `data/raw`, `data/chunks`, `data/chroma`, and `data/static_index.json` and can be rebuilt.

---

## 1. How to Use This Plan

This document converts `architecture.md` into an executable, phase-by-phase build plan. Each phase has:

- a clear goal,
- prerequisites,
- numbered tasks,
- files to create or modify,
- interfaces and contracts,
- acceptance criteria,
- verification commands,
- a demo checkpoint.

### 1.1 Build rules

1. Build phases in order. Do not start a phase until the previous phase gate passes.
2. Keep the five approved URLs as the only corpus. Never add a page during implementation.
3. Keep Loading, Chunking, Embedding, and Retrieval as separate modules and runnable stages.
4. The LLM writes only the answer body. The backend selects and injects the citation.
5. The backend appends `Last updated from sources: <date>`; the LLM never generates it.
6. Do not log or store raw user messages or PII.
7. Every phase ends with tests, a working demo checkpoint, and an updated README if commands changed.
8. Prefer small commits at phase boundaries.

### 1.2 Definition of Done for every phase

A phase is done only when all of the following are true:

- [ ] All tasks in the phase are complete.
- [ ] All files listed for the phase exist and are wired into the application.
- [ ] The phase's acceptance criteria pass.
- [ ] Relevant unit/integration tests pass.
- [ ] No secrets, real PII, or unauthorized URLs are present in code or artifacts.
- [ ] The demo checkpoint can be shown without manual code edits.
- [ ] README or run commands are updated if the phase changes them.

### 1.3 Phase map

| Implementation phase | Architecture phase | RAG stage / area | Main outcome |
|---|---|---|---|
| Phase 0 | Phase 0 | Foundation | Skeleton, config, models, health/meta |
| Phase 1 | Phase 1 | Loading | Five raw documents + ingestion report |
| Phase 2 | Phase 2 | Chunking | `chunks.jsonl` with metadata |
| Phase 3 | Phase 3 | Embedding | Populated ChromaDB + build manifest |
| Phase 4 | Phase 4 | Retrieval | Query embedding, top-k, context, citation |
| Phase 5 | Phase 4 | Guardrails + generation | Safety checks, Groq client, response validation |
| Phase 6 | Phase 4 | API + response layer | `/api/chat` orchestration and error mapping |
| Phase 7 | Phase 5 | UI + integration | Working chat UI with all response states |
| Phase 8 | Phase 6 | QA + demo | Acceptance, security, and demo readiness |

> Architecture Phase 4 (“Retrieval + generation”) is split into implementation Phases 4–6 so retrieval, safety/generation, and API wiring can be tested independently.

---

## 2. Phase 0 — Foundation and Configuration

### 2.1 Goal

Create the project skeleton, dependency list, environment template, shared configuration, API models, and a minimal FastAPI app with health and meta endpoints.

### 2.2 Prerequisites

- Python 3.11 installed.
- A terminal in the project root.
- A Groq API key available for later phases (not needed to start Phase 0).

### 2.3 Tasks

1. Create the directory skeleton:
   ```text
   backend/
   ingestion/
   frontend/
   tests/
   data/raw/
   data/chunks/
   data/chroma/
   ```
2. Create `.gitignore` with `.venv/`, `.env`, `__pycache__/`, `data/chroma/`, and local artifacts.
3. Create `requirements.txt` with:
   ```text
   fastapi
   uvicorn[standard]
   requests
   beautifulsoup4
   sentence-transformers
   chromadb
   groq
   python-dotenv
   langchain-text-splitters
   pytest
   httpx
   ```
4. Create `.env.example` with all configuration keys and placeholders.
5. Implement `backend/config.py`:
   - load `.env`,
   - define base/data paths,
   - define `SOURCE_PAGES` with exactly five entries,
   - derive `APPROVED_URLS`,
   - define `EDUCATION_URL`,
   - define model names, chunking values, retrieval values, input limit, and date.
6. Implement `backend/models.py`:
   - `ChatRequest`,
   - `Citation`,
   - `ChatResponse`,
   - response type values,
   - optional `reason`.
7. Create `backend/__init__.py` and `ingestion/__init__.py`.
8. Create `backend/main.py` with:
   - `GET /api/health` returning placeholder dependency status,
   - `GET /api/meta` returning AMC, schemes, three examples, disclaimer, and date.
9. Create `README.md` with setup, environment, run, and test commands.
10. Create `tests/` package structure and a smoke test for config and models.
11. Create empty `data/raw`, `data/chunks`, and `data/chroma` directories with `.gitkeep` if using Git.
12. Verify the app starts and both endpoints respond.

### 2.4 Files to create or modify

| Path | Action | Purpose |
|---|---|---|
| `.gitignore` | create | Exclude secrets and generated artifacts |
| `.env.example` | create | Environment template |
| `requirements.txt` | create | Python dependencies |
| `README.md` | create | Setup and run instructions |
| `backend/__init__.py` | create | Package marker |
| `backend/config.py` | create | Settings, paths, allowlist, constants |
| `backend/models.py` | create | Pydantic request/response schemas |
| `backend/main.py` | create | FastAPI app, health/meta stubs |
| `ingestion/__init__.py` | create | Package marker |
| `ingestion/build_index.py` | create | CLI skeleton with stage argument |
| `tests/__init__.py` | create | Test package marker |
| `tests/test_config.py` | create | Allowlist/config smoke tests |
| `data/raw/.gitkeep` | create | Keep directory |
| `data/chunks/.gitkeep` | create | Keep directory |
| `data/chroma/.gitkeep` | create | Keep directory |

### 2.5 Interfaces and contracts

```python
# backend/config.py
SOURCE_PAGES: list[dict]
APPROVED_URLS: set[str]
EDUCATION_URL: str
EMBEDDING_MODEL: str
GROQ_MODEL: str
TOP_K: int
MIN_RELEVANCE: float
CHUNK_SIZE: int
CHUNK_OVERLAP: int
SOURCE_UPDATED_AT: str
MAX_MESSAGE_LENGTH: int
```

```python
# backend/models.py
class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None

class Citation(BaseModel):
    title: str
    url: str
    kind: Literal["source", "education"]

class ChatResponse(BaseModel):
    answer: str
    citation: Citation | None
    last_updated: str
    refused: bool
    type: str
    reason: str | None = None
```

### 2.6 Acceptance criteria

- [ ] `pip install -r requirements.txt` succeeds in a clean virtual environment.
- [ ] `uvicorn backend.main:app --reload --port 8000` starts without import errors.
- [ ] `GET /api/health` returns HTTP 200 with a JSON status object.
- [ ] `GET /api/meta` returns the AMC, four scheme names, exactly three example questions, the disclaimer, and `last_updated`.
- [ ] `APPROVED_URLS` contains exactly five URLs.
- [ ] No URL outside the approved list is present in configuration.
- [ ] `.env` is ignored by Git and no real key is committed.
- [ ] `ChatRequest` rejects empty messages and messages over 500 characters.
- [ ] `ChatResponse` accepts every planned response type.
- [ ] No PII fields exist in any model or UI placeholder.

### 2.7 Verification commands

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn backend.main:app --reload --port 8000
Invoke-RestMethod http://localhost:8000/api/health
Invoke-RestMethod http://localhost:8000/api/meta
pytest -q
```

### 2.8 Demo checkpoint

Show the project tree, `APPROVED_URLS`, and working `/api/health` and `/api/meta` responses.

---

## 3. Phase 1 — Loading

### 3.1 Goal

Fetch and extract the five approved Groww pages into normalized, metadata-rich JSON documents and produce an ingestion report.

### 3.2 Prerequisites

- Phase 0 gate passed.
- Network access to the five approved URLs.
- No extra pages are allowed.

### 3.3 Tasks

1. Implement `fetch_html(url)`:
   - reject any URL not in `APPROVED_URLS`,
   - send a descriptive user agent,
   - use a 30-second timeout,
   - retry transient failures up to two times,
   - reject non-200 responses,
   - cap response size at 5 MB,
   - return HTML text.
2. Implement `extract_main_text(html)`:
   - parse with BeautifulSoup,
   - remove `script`, `style`, `noscript`, `nav`, `footer`, `header`, `aside`, `svg`, and obvious ad/cookie elements,
   - prefer `main`, then `article`, then `body`,
   - extract headings, paragraphs, and tables,
   - preserve label/value adjacency,
   - normalize whitespace,
   - raise an error if extracted text is under 200 characters.
3. Implement `load_page(page)`:
   - call `fetch_html`,
   - call `extract_main_text`,
   - attach `doc_id`, `source_url`, `page_title`, `page_type`, `scheme_name`, `category`, `amc`, `fetched_at`, `ingested_at`, `content_hash`, and `http_status`.
4. Implement `load_all_pages()`:
   - iterate the five source pages,
   - catch and record per-page failures,
   - continue when other pages succeed,
   - return documents plus report data.
5. Implement `save_documents(documents, report)`:
   - write one UTF-8 JSON file per document to `data/raw/<doc_id>.json`,
   - write `data/raw/ingestion_report.json`.
6. Implement `ingestion/build_index.py` with `--stage` support:
   - `load`: run loading only,
   - `chunk`, `embed`, `all`, `verify`: stub or wire in later phases.
7. Add `tests/test_loader.py` with mocked HTTP responses:
   - only allowlisted URLs are requested,
   - no link following,
   - empty extraction raises,
   - metadata fields are present,
   - report captures failures.
8. Run the loader against the live pages and inspect the artifacts.

### 3.4 Files to create or modify

| Path | Action | Purpose |
|---|---|---|
| `ingestion/loader.py` | create | Fetch and extract approved pages |
| `ingestion/build_index.py` | modify | Add `--stage load` |
| `tests/test_loader.py` | create | Loader unit tests |
| `data/raw/<doc_id>.json` | generated | One normalized document per page |
| `data/raw/ingestion_report.json` | generated | Load report |

### 3.5 Interfaces and contracts

```python
def fetch_html(url: str) -> str: ...
def extract_main_text(html: str) -> str: ...
def load_page(page: dict) -> dict: ...
def load_all_pages() -> tuple[list[dict], dict]: ...
def save_documents(documents: list[dict], report: dict) -> None: ...
```

### 3.6 Acceptance criteria

- [ ] Exactly five allowlisted URLs are attempted.
- [ ] No URL outside `APPROVED_URLS` is fetched.
- [ ] No hyperlink is followed.
- [ ] Every successful document contains all required metadata fields.
- [ ] Every successful document has at least 200 characters of extracted text.
- [ ] The ingestion report lists loaded documents, failed URLs, warnings, and the ingestion date.
- [ ] If fewer than three documents load, the build aborts with a clear error.
- [ ] Extraction failures are visible, not silently ignored.
- [ ] No third-party source or screenshot is used.
- [ ] `pytest tests/test_loader.py -q` passes.
- [ ] Manual inspection confirms that key labels such as “Expense Ratio”, “Exit Load”, and “Minimum SIP” are present where the page provides them.

### 3.7 Verification commands

```powershell
python -m ingestion.build_index --stage load
Get-ChildItem data/raw
Get-Content data/raw/ingestion_report.json
pytest tests/test_loader.py -q
```

### 3.8 Demo checkpoint

Show the five raw JSON files, their titles and URLs, and the ingestion report. Point out that no extra pages were fetched.

---

## 4. Phase 2 — Chunking

### 4.1 Goal

Split each normalized document into overlapping, metadata-tagged chunks that preserve facts and can be embedded and retrieved independently.

### 4.2 Prerequisites

- Phase 1 gate passed.
- At least three raw documents present, ideally all five.

### 4.3 Tasks

1. Implement `chunk_document(doc)`:
   - use `RecursiveCharacterTextSplitter`,
   - set `chunk_size=CHUNK_SIZE` (900),
   - set `chunk_overlap=CHUNK_OVERLAP` (180),
   - use separators `["\n\n", "\n", ". ", " ", ""]`,
   - pre-segment by headings when headings are available,
   - merge chunks shorter than `MIN_CHUNK_SIZE` (100) with a neighbor in the same section.
2. Attach inherited metadata to every chunk:
   - `chunk_id`, `doc_id`, `source_url`, `page_title`, `page_type`, `scheme_name`, `category`, `chunk_index`, `text`, `char_count`, `ingested_at`.
3. Assign deterministic IDs in the form `<doc_id>::<index:04d>`.
4. Deduplicate identical text within the same document.
5. Implement `chunk_all_documents()`:
   - read every `data/raw/*.json` except `ingestion_report.json`,
   - fail clearly if no documents exist,
   - flatten and return chunks.
6. Implement `save_chunks(chunks)`:
   - write UTF-8 JSONL to `data/chunks/chunks.jsonl`.
7. Wire `python -m ingestion.build_index --stage chunk`.
8. Add `tests/test_chunker.py`:
   - metadata inheritance,
   - chunk size and overlap,
   - unique IDs,
   - no wrong-scheme attribution,
   - tiny-fragment merging.
9. Inspect at least ten sample chunks manually.

### 4.4 Files to create or modify

| Path | Action | Purpose |
|---|---|---|
| `ingestion/chunker.py` | create | Recursive chunking and metadata |
| `ingestion/build_index.py` | modify | Add `--stage chunk` |
| `tests/test_chunker.py` | create | Chunker unit tests |
| `data/chunks/chunks.jsonl` | generated | Chunk dataset |

### 4.5 Interfaces and contracts

```python
def chunk_document(doc: dict) -> list[dict]: ...
def chunk_all_documents() -> list[dict]: ...
def save_chunks(chunks: list[dict]) -> None: ...
```

### 4.6 Acceptance criteria

- [ ] Every chunk has an approved `source_url`.
- [ ] Every chunk has a unique `chunk_id`.
- [ ] Every chunk has `doc_id`, `chunk_index`, `text`, and `char_count`.
- [ ] Chunk length is at most `CHUNK_SIZE` except unavoidable edge cases.
- [ ] Adjacent chunks overlap.
- [ ] No chunk is attributed to the wrong scheme.
- [ ] Label/value facts are not split mid-value in the sample inspection.
- [ ] `chunks.jsonl` is valid JSONL and UTF-8.
- [ ] `pytest tests/test_chunker.py -q` passes.

### 4.7 Verification commands

```powershell
python -m ingestion.build_index --stage chunk
Get-Content data/chunks/chunks.jsonl -TotalCount 3
pytest tests/test_chunker.py -q
```

### 4.8 Demo checkpoint

Show three chunks from different schemes with their metadata and explain how overlap preserves context.

---

## 5. Phase 3 — Embedding and Index Build

### 5.1 Goal

Embed every chunk with `all-MiniLM-L6-v2` and persist vectors, text, and citation metadata in ChromaDB.

### 5.2 Prerequisites

- Phase 2 gate passed.
- `chunks.jsonl` exists and is non-empty.
- Internet access for the first model download, if not cached.

### 5.3 Tasks

1. Implement `get_embedding_model()`:
   - lazily load `SentenceTransformer(EMBEDDING_MODEL)`,
   - reuse a single instance per process.
2. Implement `get_chroma_collection()`:
   - create `chromadb.PersistentClient(path=CHROMA_PATH)`,
   - get or create collection `CHROMA_COLLECTION`,
   - set `metadata={"hnsw:space": "cosine"}`.
3. Implement `embed_chunks(chunks)`:
   - validate that chunks are non-empty,
   - extract texts, IDs, and metadata,
   - encode with `normalize_embeddings=True`,
   - use batch size 32,
   - `upsert` IDs, documents, metadata, and embeddings.
4. Implement `verify_collection(expected_count)`:
   - check collection count,
   - check vector dimension (384) from a sample,
   - check that metadata includes `source_url` and `doc_id`.
5. Write `data/chroma/build_manifest.json` with:
   - collection name,
   - embedding model,
   - embedding dimension,
   - chunk count,
   - source date,
   - build timestamp,
   - document hashes.
6. Wire `python -m ingestion.build_index --stage embed`, `--stage all`, and `--verify`.
7. Add `tests/test_embedder.py`:
   - mock the model for speed,
   - use a temporary Chroma path,
   - assert dimension and count,
   - assert idempotent re-run,
   - assert cosine collection metadata.
8. Run a smoke-test similarity query.

### 5.4 Files to create or modify

| Path | Action | Purpose |
|---|---|---|
| `ingestion/embedder.py` | create | Embedding and Chroma upsert |
| `ingestion/build_index.py` | modify | Add embed/all/verify stages |
| `tests/test_embedder.py` | create | Embedder unit tests |
| `data/chroma/` | generated | Persistent vector store |
| `data/chroma/build_manifest.json` | generated | Build provenance |

### 5.5 Interfaces and contracts

```python
def get_embedding_model() -> SentenceTransformer: ...
def get_chroma_collection(): ...
def embed_chunks(chunks: list[dict]) -> None: ...
def verify_collection(expected_count: int) -> dict: ...
```

### 5.6 Acceptance criteria

- [ ] `all-MiniLM-L6-v2` loads successfully.
- [ ] Every chunk has an embedding.
- [ ] Embeddings are normalized.
- [ ] Vector dimension is 384.
- [ ] Collection count equals the number of chunks.
- [ ] Metadata includes `source_url`, `doc_id`, `page_title`, `page_type`, `scheme_name`, `category`, `chunk_index`, and `ingested_at`.
- [ ] Collection uses cosine space.
- [ ] Re-running the index does not duplicate records.
- [ ] The build manifest exists and matches the collection.
- [ ] A smoke-test query returns at least one result.
- [ ] `pytest tests/test_embedder.py -q` passes.

### 5.7 Verification commands

```powershell
python -m ingestion.build_index --stage embed
python -m ingestion.build_index --verify
Get-Content data/chroma/build_manifest.json
pytest tests/test_embedder.py -q
```

### 5.8 Demo checkpoint

Show the collection count, manifest, and a sample query with returned chunk IDs and scores.

---

## 6. Phase 4 — Retrieval

### 6.1 Goal

Given a user question, resolve the scheme, embed the query, retrieve top-k chunks, assemble context, and select exactly one citation.

### 6.2 Prerequisites

- Phase 3 gate passed.
- ChromaDB collection is populated.
- Embedding model loads.

### 6.3 Tasks

1. Implement `backend/schemes.py`:
   - define the five-entry scheme registry with `doc_id`, display name, aliases, URL, page type, and category,
   - implement `resolve_scheme(query)` returning resolved, ambiguous, none, or out-of-scope,
   - normalize query text and match the longest alias first,
   - implement `get_scheme(doc_id)` and `list_schemes()`.
2. Implement `backend/retriever.py`:
   - `retrieve(query, target_doc_id=None, top_k=TOP_K)`:
     - embed the query with the same model,
     - use a metadata filter when `target_doc_id` is known,
     - query Chroma with `include=["documents", "metadatas", "distances"]`,
     - convert cosine distance to similarity (`1 - distance`),
     - filter below `MIN_RELEVANCE`,
     - sort by similarity descending.
   - `assemble_context(records, max_chars)`:
     - deduplicate by text hash,
     - format source labels with title, URL, type, category, and text,
     - stop before `MAX_CONTEXT_CHARS`,
     - prefer resolved-scheme chunks.
   - `select_citation(records, target_doc_id, intent)`:
     - apply the citation rules from `architecture.md`,
     - return exactly one approved source or education URL.
3. Add a retrieval result structure containing chunks, context, citation, top score, and target scheme.
4. Add structured retrieval logging:
   - chunk IDs,
   - doc IDs,
   - similarity scores,
   - selected citation,
   - no raw query text by default.
5. Add `tests/test_schemes.py`:
   - alias resolution for all four schemes,
   - AMC aliases,
   - ambiguity,
   - unknown scheme,
   - no scheme.
6. Add `tests/test_retriever.py`:
   - top-k respected,
   - metadata filter applied,
   - threshold filtering,
   - context formatting,
   - citation selection,
   - empty results.
7. Run a manual retrieval for one factual query and inspect the scores.

### 6.4 Files to create or modify

| Path | Action | Purpose |
|---|---|---|
| `backend/schemes.py` | create | Scheme registry and resolver |
| `backend/retriever.py` | create | Query embedding, top-k, context, citation |
| `backend/config.py` | modify | Add `MIN_RELEVANCE` and `MAX_CONTEXT_CHARS` if missing |
| `tests/test_schemes.py` | create | Scheme resolution tests |
| `tests/test_retriever.py` | create | Retrieval tests |

### 6.5 Interfaces and contracts

```python
def resolve_scheme(query: str) -> SchemeResolution: ...
def get_scheme(doc_id: str) -> dict | None: ...
def list_schemes() -> list[dict]: ...

def retrieve(query: str, target_doc_id: str | None = None, top_k: int = TOP_K) -> RetrievalResult: ...
def assemble_context(records: list[dict], max_chars: int = MAX_CONTEXT_CHARS) -> str: ...
def select_citation(records: list[dict], target_doc_id: str | None, intent: str) -> Citation: ...
```

### 6.6 Acceptance criteria

- [ ] All four scheme aliases resolve correctly.
- [ ] AMC aliases resolve to the AMC page.
- [ ] Multiple distinct schemes produce an ambiguity result.
- [ ] Unknown schemes or other AMCs produce an out-of-scope result.
- [ ] Query embedding uses the same model as ingestion.
- [ ] Top-k is respected.
- [ ] Metadata filtering is applied when a scheme is resolved.
- [ ] Results below `MIN_RELEVANCE` are excluded.
- [ ] No relevant results produce a not-found signal, not a guess.
- [ ] Context includes title, URL, type, category, and chunk text.
- [ ] Exactly one approved citation is selected.
- [ ] No query text is persisted.
- [ ] `pytest tests/test_schemes.py tests/test_retriever.py -q` passes.

### 6.7 Verification commands

```powershell
pytest tests/test_schemes.py tests/test_retriever.py -q
python -c "from backend.retriever import retrieve; print(retrieve('What is the exit load for HDFC Mid Cap Fund Direct Growth?'))"
```

### 6.8 Demo checkpoint

Show the resolved scheme, top-k chunk IDs, similarity scores, assembled context length, and selected citation for one query.

---

## 7. Phase 5 — Guardrails, Generation, and Response Validation

### 7.1 Goal

Implement deterministic safety checks, the Groq generation client, response templates, citation injection, sentence/freshness validation, and safe fallbacks.

### 7.2 Prerequisites

- Phase 4 gate passed.
- `GROQ_API_KEY` configured in `.env`.
- Model `qwen/qwen3.8-27b` available through Groq.

### 7.3 Tasks

1. Implement `backend/guardrails.py`:
   - `validate_input(message)`:
     - trim,
     - reject empty,
     - reject over `MAX_MESSAGE_LENGTH`,
     - strip control characters.
   - `detect_pii(text)`:
     - PAN-like pattern,
     - Aadhaar-like pattern,
     - email,
     - Indian phone,
     - OTP near keyword,
     - account number near keyword,
     - return PII types, not values.
   - `classify_intent(text, scheme_resolution=None)`:
     - run safety checks first: PII → advice → performance → out-of-scope,
     - then use `scheme_resolution` to choose clarification vs factual,
     - use phrase-level patterns, not isolated keywords,
     - apply a factual override for supported fact terms when no advice phrase is present,
     - treat explicit other-AMC/non-MF requests as out-of-scope; let the scheme resolver handle unknown scheme names.
2. Implement `backend/llm_client.py`:
   - define the system prompt from `architecture.md`,
   - `build_prompt(question, context)`,
   - `generate_answer(question, context)` using Groq,
   - temperature 0.0,
   - max tokens 220,
   - timeout 20 seconds,
   - retry once on timeout/429/5xx,
   - no retry on 401/403,
   - strip markdown fences,
   - return `NOT_FOUND` when appropriate.
3. Implement `backend/response.py`:
   - `compose_factual`,
   - `compose_refusal`,
   - `compose_performance`,
   - `compose_privacy`,
   - `compose_not_found`,
   - `compose_out_of_scope`,
   - `compose_clarification`,
   - `compose_error`,
   - `strip_urls`,
   - `count_sentences`,
   - `validate_response`,
   - `safe_fallback`.
4. Enforce the response rules:
   - exactly one citation,
   - citation from metadata, not the LLM,
   - ≤ 3 answer sentences,
   - freshness line,
   - no advice/performance/PII echo,
   - no raw HTML.
5. Add `tests/test_guardrails.py`:
   - PII patterns,
   - advice vs factual,
   - performance,
   - out-of-scope,
   - clarification,
   - length limits.
6. Add `tests/test_response.py`:
   - factual template,
   - refusal template,
   - privacy template,
   - not-found template,
   - out-of-scope template,
   - clarification template,
   - citation injection,
   - URL stripping,
   - sentence count,
   - freshness line,
   - safe fallback.
7. Mock Groq in tests; never call the real API in unit tests.
8. Run a manual generation for one factual query and inspect the raw LLM output before composition.

### 7.4 Files to create or modify

| Path | Action | Purpose |
|---|---|---|
| `backend/guardrails.py` | create | PII, advice, performance, scope, intent |
| `backend/llm_client.py` | create | Groq client and prompt |
| `backend/response.py` | create | Templates, citation injection, validation |
| `tests/test_guardrails.py` | create | Guardrail tests |
| `tests/test_response.py` | create | Response composition/validation tests |

### 7.5 Interfaces and contracts

```python
def validate_input(message: str) -> str: ...
def detect_pii(text: str) -> list[str]: ...
def classify_intent(text: str, scheme_resolution=None) -> Intent: ...

def build_prompt(question: str, context: str) -> list[dict]: ...
def generate_answer(question: str, context: str) -> str: ...

def compose_factual(answer: str, citation: Citation, date: str) -> ChatResponse: ...
def compose_refusal(citation: Citation, date: str) -> ChatResponse: ...
def compose_privacy(citation: Citation, date: str) -> ChatResponse: ...
def compose_not_found(citation: Citation, date: str) -> ChatResponse: ...
def compose_out_of_scope(citation: Citation, date: str) -> ChatResponse: ...
def compose_clarification(citation: Citation, date: str) -> ChatResponse: ...
def validate_response(response: ChatResponse) -> ChatResponse: ...
def safe_fallback(intent: str, citation: Citation | None, date: str) -> ChatResponse: ...
```

### 7.6 Acceptance criteria

- [ ] PII detection catches PAN, Aadhaar, email, phone, OTP, and account-number patterns.
- [ ] PII values are not echoed or logged.
- [ ] Advice questions are refused with the education link.
- [ ] Performance questions receive a factual pointer with no comparison or prediction.
- [ ] Out-of-scope questions receive the AMC link.
- [ ] Scheme-specific questions with no scheme receive a clarification with the AMC link.
- [ ] Factual questions are not falsely refused.
- [ ] The prompt includes the context, question, and all safety rules.
- [ ] The LLM is told not to emit URLs, citations, or freshness lines.
- [ ] URLs emitted by the LLM are stripped.
- [ ] Exactly one citation is injected by the backend.
- [ ] The answer body is ≤ 3 sentences.
- [ ] The freshness line is present and correctly formatted.
- [ ] Invalid output falls back safely.
- [ ] `pytest tests/test_guardrails.py tests/test_response.py -q` passes.

### 7.7 Verification commands

```powershell
pytest tests/test_guardrails.py tests/test_response.py -q
python -c "from backend.guardrails import detect_pii; print(detect_pii('My PAN is ABCDE1234F'))"
```

### 7.8 Demo checkpoint

Show:
- one factual generation with a backend-injected citation,
- one advice refusal,
- one performance redirect,
- one PII warning,
- one clarification.

---

## 8. Phase 6 — API and Response Layer

### 8.1 Goal

Wire the full pipeline into FastAPI, expose the chat/health/meta endpoints, map errors, and ensure every response type is correct and stateless.

### 8.2 Prerequisites

- Phase 5 gate passed.
- Guardrails, retrieval, LLM client, and response composer are importable.

### 8.3 Tasks

1. Update `backend/models.py`:
   - `ResponseType` values,
   - `Citation.kind`,
   - optional `reason`.
2. Implement `backend/main.py`:
   - `POST /api/chat`:
     1. validate input,
     2. detect PII,
     3. classify safety intent (advice, performance, out-of-scope),
     4. return the safe response when a safety intent matches,
     5. resolve scheme,
     6. classify clarification vs factual using the resolution,
     7. retrieve,
     8. handle no-context fallback,
     9. generate answer,
     10. compose and validate,
     11. return `ChatResponse`.
   - `GET /api/health`:
     - vector store status,
     - collection count,
     - embedding model status,
     - LLM key configured,
     - source date.
   - `GET /api/meta`:
     - AMC,
     - scheme names,
     - exactly three examples,
     - disclaimer and long disclaimer,
     - last updated,
     - max message length.
   - Optional `GET /api/debug/retrieval` only when `DEMO_DEBUG=true`.
3. Add request ID middleware and `X-Request-ID` response header.
4. Add CORS restricted to the demo origin.
5. Map errors:
   - 422 invalid input,
   - 503 vector store/embedding/LLM unavailable,
   - 500 unexpected.
6. Serve the frontend static directory after API routes are registered.
7. Add `tests/test_api.py`:
   - factual response,
   - refusal response,
   - privacy warning,
   - not-found,
   - out-of-scope,
   - clarification,
   - empty input,
   - oversized input,
   - health,
   - meta,
   - statelessness across two requests.
8. Mock the LLM and retrieval layer in API tests for determinism.

### 8.4 Files to create or modify

| Path | Action | Purpose |
|---|---|---|
| `backend/main.py` | modify | Full API orchestration |
| `backend/models.py` | modify | Response types and citation kind |
| `tests/test_api.py` | create | API contract tests |
| `frontend/` | placeholder | Static mount target |

### 8.5 Interfaces and contracts

```http
POST /api/chat
Content-Type: application/json

{"message": "...", "session_id": "optional"}
```

```json
{
  "answer": "...",
  "citation": {"title": "...", "url": "...", "kind": "source"},
  "last_updated": "2026-12-06",
  "refused": false,
  "type": "factual",
  "reason": null
}
```

```http
GET /api/health
GET /api/meta
```

### 8.6 Acceptance criteria

- [ ] Factual query returns `type: "factual"` and exactly one approved citation.
- [ ] Advice query returns `type: "refusal"` with an education link.
- [ ] Performance query returns a refusal/redirect with no performance claim.
- [ ] PII input returns `type: "privacy_warning"` with the AMC link.
- [ ] Unknown scheme or other AMC returns `type: "out_of_scope"` with the AMC link.
- [ ] Missing scheme returns `type: "clarification"` with the AMC link.
- [ ] No relevant context returns `type: "not_found"` with an approved link.
- [ ] Empty or oversized input returns HTTP 422.
- [ ] Unavailable dependencies return HTTP 503.
- [ ] Unexpected errors return HTTP 500 without stack traces.
- [ ] Every assistant answer includes the freshness line.
- [ ] Health and meta endpoints work.
- [ ] Two consecutive requests do not share state.
- [ ] No raw user message is written to logs.
- [ ] `pytest tests/test_api.py -q` passes.

### 8.7 Verification commands

```powershell
uvicorn backend.main:app --reload --port 8000
Invoke-RestMethod http://localhost:8000/api/health
Invoke-RestMethod http://localhost:8000/api/meta
pytest tests/test_api.py -q
```

### 8.8 Demo checkpoint

Call `/api/chat` for:
- a factual question,
- an advice question,
- a performance question,
- a PII input,
- an out-of-scope question,
- a missing-scheme question.

Show the `type`, `citation`, `refused`, and freshness fields.

---

## 9. Phase 7 — UI and Integration

### 9.1 Goal

Build the chat UI, connect it to the API, and render every response state correctly.

### 9.2 Prerequisites

- Phase 6 gate passed.
- API running locally.
- `/api/meta` returns the three examples and disclaimer.

### 9.3 Tasks

1. Create `frontend/index.html`:
   - header with product name and “Facts-only” badge,
   - welcome headline,
   - exactly three example question buttons,
   - message list,
   - composer at the bottom,
   - disclaimer near the composer.
2. Create `frontend/styles.css`:
   - chat transcript above,
   - input pinned to the bottom,
   - responsive desktop/mobile layout,
   - distinct user and assistant bubbles,
   - citation styling,
   - refusal, privacy, and not-found styling,
   - focus states and sufficient contrast.
3. Create `frontend/app.js`:
   - fetch `/api/meta` on load,
   - render the three examples,
   - submit example or typed question,
   - manage UI states: idle, submitting, loading, answered, refused, warned, not_found, out_of_scope, clarification, error,
   - render answer text with `textContent`,
   - render one citation link with `target="_blank"` and `rel="noopener noreferrer"`,
   - render the freshness line,
   - show loading indicator,
   - handle empty input,
   - preserve input on error and offer retry,
   - keep messages in memory only; no `localStorage`.
4. Add accessibility:
   - input label,
   - `aria-live="polite"` for messages,
   - keyboard support (Enter sends, Shift+Enter newline),
   - focus management,
   - reduced-motion support.
5. Ensure the static frontend is mounted after API routes.
6. Run manual UI checks for all response types.
7. Test at mobile and desktop widths.

### 9.4 Files to create or modify

| Path | Action | Purpose |
|---|---|---|
| `frontend/index.html` | create | Chat structure |
| `frontend/styles.css` | create | Layout and visual states |
| `frontend/app.js` | create | API calls and rendering |
| `backend/main.py` | modify | Static mount if not already present |
| `README.md` | modify | UI run instructions |

### 9.5 Acceptance criteria

- [ ] Welcome line is visible.
- [ ] Exactly three example questions are visible and clickable.
- [ ] Clicking an example submits it.
- [ ] Input is at the bottom; messages appear above.
- [ ] Disclaimer is visible at all times.
- [ ] Loading state appears while waiting.
- [ ] Factual answer renders with one clickable citation.
- [ ] Citation opens the approved page in a new tab.
- [ ] Freshness line is visible.
- [ ] Refusal, privacy, not-found, out-of-scope, and clarification states render distinctly.
- [ ] Empty input does not submit.
- [ ] Long input is limited client-side and server-side.
- [ ] Error state preserves the question and offers retry.
- [ ] Layout is responsive.
- [ ] Keyboard and focus behavior work.
- [ ] No PII fields exist in the UI.
- [ ] No message is stored in `localStorage`.
- [ ] No raw HTML from the API is rendered.

### 9.6 Verification commands

```powershell
uvicorn backend.main:app --reload --port 8000
Start-Process http://localhost:8000
```

Manual checks:

1. Click all three examples.
2. Ask a factual question.
3. Ask an advice question.
4. Ask a performance question.
5. Paste a fake email or PAN.
6. Ask about another AMC.
7. Ask a scheme-specific question without naming a scheme.
8. Submit an empty input.
9. Resize to mobile width.

### 9.7 Demo checkpoint

Walk through the full UI: welcome, examples, factual answer, citation, refusal, privacy warning, not-found, and error/retry.

---

## 10. Phase 8 — QA, Security, and Demo Readiness

### 10.1 Goal

Verify the complete product against the PRD and architecture, close security gaps, calibrate retrieval, and prepare the demo script.

### 10.2 Prerequisites

- Phase 7 gate passed.
- Full stack runs locally.
- All generated artifacts exist.

### 10.3 Tasks

1. Run the complete test suite.
2. Add `tests/test_acceptance.py` for end-to-end acceptance checks with mocked LLM responses:
   - only approved URLs in citations,
   - one citation per answer,
   - ≤ 3 sentences,
   - freshness line,
   - refusal,
   - privacy,
   - not-found,
   - out-of-scope,
   - clarification,
   - statelessness.
3. Run the PRD acceptance checklist.
4. Run the security checklist:
   - no API key in frontend,
   - `.env` ignored,
   - no PII in logs or artifacts,
   - citation allowlist enforced,
   - input length capped,
   - answer text rendered as text,
   - external links safe,
   - CORS restricted,
   - ChromaDB not exposed,
   - debug endpoint disabled by default.
5. Calibrate `MIN_RELEVANCE` with at least ten sample queries:
   - factual queries should retrieve relevant chunks,
   - unrelated queries should fall below threshold,
   - record the chosen value in `.env.example` and README.
6. Verify generated artifacts:
   - five raw documents,
   - valid `chunks.jsonl`,
   - non-empty Chroma collection,
   - build manifest.
7. Verify only the five approved URLs appear in citations and artifacts.
8. Measure rough latency for a typical query.
9. Write the demo script:
   - welcome and disclaimer,
   - factual expense ratio,
   - ELSS lock-in,
   - exit load,
   - advice refusal,
   - PII warning,
   - out-of-scope fallback,
   - citation verification.
10. Update `README.md` with:
    - clean setup,
    - environment variables,
    - index build,
    - server run,
    - test command,
    - troubleshooting,
    - demo limitations.
11. Run a clean-setup rehearsal: fresh virtual environment, install, build index, start server, run the demo.

### 10.4 Files to create or modify

| Path | Action | Purpose |
|---|---|---|
| `tests/test_acceptance.py` | create | End-to-end acceptance checks |
| `README.md` | modify | Final runbook and demo instructions |
| `.env.example` | modify | Final calibrated defaults |
| `docs/Implementation.md` | modify | Mark phase status if used as a checklist |

### 10.5 Acceptance criteria

- [ ] `pytest -q` passes.
- [ ] All PRD acceptance criteria pass.
- [ ] All architecture traceability checks pass.
- [ ] Only the five approved URLs are used in ingestion and citations.
- [ ] No internal links or extra pages were scraped.
- [ ] Every answer has exactly one link and the freshness line.
- [ ] Advice, performance, out-of-scope, privacy, clarification, and not-found paths work.
- [ ] No PII is stored or echoed.
- [ ] No performance claims are generated.
- [ ] No secrets are exposed.
- [ ] The debug endpoint is disabled by default.
- [ ] The demo runs from a clean setup.
- [ ] Typical query latency is acceptable for a demo.
- [ ] The demo script can be completed without code changes.

### 10.6 Verification commands

```powershell
pytest -q
python -m ingestion.build_index --stage all
python -m ingestion.build_index --verify
uvicorn backend.main:app --port 8000
```

### 10.7 Demo checkpoint

Run the complete demo script end-to-end and show the acceptance checklist with every item checked.

---

## 11. Cross-Phase Standards

### 11.1 Logging

- Do not log raw user messages.
- Log `request_id`, route, response type, intent, citation `doc_id`, retrieval top score, latency, and error code.
- Never log PII, API keys, or full prompts containing user text.
- Log ingestion failures and extraction warnings.

### 11.2 Testing

- Unit tests must not call live Groww pages or the real Groq API.
- Use mocked HTTP, mocked LLM responses, and temporary Chroma paths.
- Use fake PII values only.
- Add a regression test for every bug fixed.
- Keep tests deterministic.

### 11.3 Artifacts

- Raw documents, chunks, and Chroma data are generated artifacts.
- Do not hand-edit generated artifacts.
- Rebuild the index after changing chunking, embedding, or source pages.
- Keep `build_manifest.json` with the collection.

### 11.4 Security

- Keep the Groq key in `.env` only.
- Validate citation URLs against the allowlist.
- Render answer text with `textContent`.
- Use `rel="noopener noreferrer"` on external links.
- Disable debug features outside demo mode.
- Do not add analytics or third-party trackers.

### 11.5 Git and commits

- Commit at phase boundaries.
- Keep commits focused: one phase or one fix per commit.
- Do not commit `.env`, generated Chroma data, or real user data.
- Include test updates with code changes.

---

## 12. Phase Gate Checklist

| Gate | Required evidence |
|---|---|
| Phase 0 | App starts; `/api/health` and `/api/meta` respond; config allowlist is exactly five URLs |
| Phase 1 | Five raw documents and ingestion report; no extra URLs |
| Phase 2 | `chunks.jsonl` with metadata, overlap, and no wrong-scheme attribution |
| Phase 3 | Chroma collection count matches chunks; manifest exists; smoke query works |
| Phase 4 | Scheme resolution, top-k retrieval, context assembly, and one citation work |
| Phase 5 | Guardrail and response tests pass; citation injection and freshness line work |
| Phase 6 | All API response types work; 422/503/500 handling works; stateless |
| Phase 7 | UI shows welcome, examples, disclaimer, states, citation, and responsive layout |
| Phase 8 | Full test suite, acceptance checklist, security checklist, and demo script pass |

---

## 13. Requirement-to-Phase Traceability

| Requirement | Primary phase | Verification |
|---|---|---|
| FR-01 Factual answers | 4, 5, 6 | Retrieval + API factual test |
| FR-02 Core fact types | 1, 2, 4 | Fixture queries and sample chunks |
| FR-03 One citation | 5, 6 | Response validator + API test |
| FR-04 ≤ 3 sentences | 5 | Sentence-count tests |
| FR-05 Freshness line | 5 | Response template tests |
| FR-06 Refuse advice | 5, 6 | Guardrail + API tests |
| FR-07 No performance claims | 5, 6 | Performance guardrail tests |
| FR-08 PII detection | 5 | PII pattern tests |
| FR-09 No PII storage | 0, 5, 8 | Logging review + security checklist |
| FR-10 Transparent fallback | 4, 5, 6 | Not-found tests |
| FR-11 No scheme named | 4, 5, 6 | Scheme resolver + clarification tests |
| FR-12 Empty/long input | 0, 6 | Model/API validation tests |
| FR-13 Loading state | 7 | Manual UI test |
| FR-14 Safe errors | 6, 7 | API error tests + UI error state |
| FR-15 Clickable examples | 7 | Manual UI test |
| FR-16 Stateless requests | 6 | Two-request API test |
| Explicit RAG stages | 1–4 | Stage commands and artifacts |
| UI welcome/examples/disclaimer | 7 | Manual UI checklist |
| Input bottom, answers top | 7 | Manual UI checklist |

---

## 14. Risk Register by Phase

| Phase | Risk | Mitigation |
|---|---|---|
| 0 | Missing or wrong dependency | Verify clean install and imports |
| 1 | Groww page structure changes | Inspect raw output; log warnings; do not add pages |
| 1 | Facts rendered client-side | Record extraction limitation; do not substitute sources |
| 2 | Facts split across chunks | Keep label/value blocks together; inspect samples |
| 2 | Wrong scheme attribution | Inherit metadata from a single document only |
| 3 | Model download slow | Pre-download; document in README |
| 3 | Chroma dimension mismatch | Rebuild on model change; verify dimension |
| 4 | Poor relevance threshold | Calibrate with sample queries |
| 4 | Ambiguous scheme | Clarify with the four scheme names |
| 5 | Advice false positives | Use phrase-level patterns and factual override |
| 5 | LLM invents URLs | Strip URLs; inject citation from metadata |
| 5 | LLM exceeds sentence limit | Retry once; then truncate/fallback |
| 6 | PII in logs | Log only metadata, never raw messages |
| 6 | Inconsistent response types | Contract tests for every type |
| 7 | UI renders HTML | Use `textContent`; sanitize links |
| 7 | Poor mobile layout | Test responsive widths |
| 8 | Uncalibrated retrieval | Run ten-query calibration |
| 8 | Demo failure from clean setup | Rehearse in a fresh virtual environment |

---

## 15. Command Reference

### 15.1 Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

### 15.2 Build stages

```powershell
python -m ingestion.build_index --stage load
python -m ingestion.build_index --stage chunk
python -m ingestion.build_index --stage embed
python -m ingestion.build_index --stage all
python -m ingestion.build_index --verify
```

### 15.3 Run the app

```powershell
uvicorn backend.main:app --reload --port 8000
```

Open `http://localhost:8000`.

### 15.4 Health and meta

```powershell
Invoke-RestMethod http://localhost:8000/api/health
Invoke-RestMethod http://localhost:8000/api/meta
```

### 15.5 Factual query

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/chat `
  -ContentType "application/json" `
  -Body '{"message":"What is the expense ratio of HDFC Large Cap Fund Direct Growth?"}'
```

### 15.6 Refusal query

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/chat `
  -ContentType "application/json" `
  -Body '{"message":"Should I buy HDFC Mid Cap Fund now?"}'
```

### 15.7 PII query

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/chat `
  -ContentType "application/json" `
  -Body '{"message":"My email is test@example.com"}'
```

### 15.8 Tests

```powershell
pytest -q
```

---

## 16. File Creation Matrix

| Path | Phase | Type | Purpose |
|---|---|---|---|
| `docs/Implementation.md` | 0 | doc | This phase-by-phase plan |
| `.gitignore` | 0 | source | Exclude secrets and artifacts |
| `.env.example` | 0 | source | Environment template |
| `requirements.txt` | 0 | source | Dependencies |
| `README.md` | 0, 8 | source | Setup and runbook |
| `backend/__init__.py` | 0 | source | Package marker |
| `backend/config.py` | 0, 4 | source | Settings and allowlist |
| `backend/models.py` | 0, 6 | source | API schemas |
| `backend/main.py` | 0, 6, 7 | source | FastAPI app and orchestration |
| `backend/schemes.py` | 4 | source | Scheme registry/resolver |
| `backend/guardrails.py` | 5 | source | Safety checks |
| `backend/retriever.py` | 4 | source | Retrieval and citation |
| `backend/llm_client.py` | 5 | source | Groq client |
| `backend/response.py` | 5 | source | Composition and validation |
| `ingestion/__init__.py` | 0 | source | Package marker |
| `ingestion/loader.py` | 1 | source | Loading stage |
| `ingestion/chunker.py` | 2 | source | Chunking stage |
| `ingestion/embedder.py` | 3 | source | Embedding stage |
| `ingestion/build_index.py` | 0–3 | source | Stage orchestration |
| `frontend/index.html` | 7 | source | Chat structure |
| `frontend/styles.css` | 7 | source | Chat styling |
| `frontend/app.js` | 7 | source | Chat behavior |
| `tests/__init__.py` | 0 | test | Test package |
| `tests/test_config.py` | 0 | test | Config smoke tests |
| `tests/test_loader.py` | 1 | test | Loading tests |
| `tests/test_chunker.py` | 2 | test | Chunking tests |
| `tests/test_embedder.py` | 3 | test | Embedding tests |
| `tests/test_schemes.py` | 4 | test | Scheme tests |
| `tests/test_retriever.py` | 4 | test | Retrieval tests |
| `tests/test_guardrails.py` | 5 | test | Guardrail tests |
| `tests/test_response.py` | 5 | test | Response tests |
| `tests/test_api.py` | 6 | test | API tests |
| `tests/test_acceptance.py` | 8 | test | Acceptance tests |
| `data/raw/*.json` | 1 | generated | Raw documents |
| `data/raw/ingestion_report.json` | 1 | generated | Ingestion report |
| `data/chunks/chunks.jsonl` | 2 | generated | Chunks |
| `data/chroma/` | 3 | generated | Vector store |
| `data/chroma/build_manifest.json` | 3 | generated | Build provenance |

---

## 17. Final Demo Script

1. Open the app and show the welcome line, three example questions, and the disclaimer.
2. Ask: **“What is the expense ratio of HDFC Large Cap Fund Direct Growth?”**
   - Show the factual answer, one citation, and freshness line.
3. Ask: **“What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?”**
   - Show the ELSS citation.
4. Ask: **“What is the exit load for HDFC Mid Cap Fund Direct Growth?”**
   - Show the Mid Cap citation.
5. Ask: **“Should I buy HDFC Mid Cap Fund now?”**
   - Show the polite refusal and education link.
6. Ask: **“Which HDFC fund will give the best returns?”**
   - Show the no-performance-claims redirect.
7. Paste a fake email or PAN.
   - Show the privacy warning and confirm no echo.
8. Ask about another AMC.
   - Show the out-of-scope message and AMC link.
9. Ask a scheme-specific question without naming a scheme.
   - Show the clarification with scheme choices.
10. Open a citation and confirm it points to an approved Groww page.
11. Show the ingestion report, chunk sample, collection count, and build manifest as RAG-stage evidence.

---

## 18. Demo Limitations

- No user accounts, history, or personalization.
- No streaming responses in v1.
- No performance analytics, return calculations, or comparisons.
- No live re-ingestion scheduler.
- No production-grade rate limiting or monitoring.
- Corpus is intentionally limited to the five approved public Groww pages.
- The assistant is facts-only and does not provide investment advice.
