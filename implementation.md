# Implementation Guide: Groww Mutual Fund FAQ Assistant (HDFC AMC)

## 1. Purpose
This document converts `architecture.md` into an executable implementation plan. It defines the chosen stack, file-by-file responsibilities, implementation order, code-level contracts, commands, and acceptance checks for the demo.

The implementation must preserve the four explicit RAG stages:

1. **Loading**
2. **Chunking**
3. **Embedding**
4. **Retrieval**

The corpus is limited to the five approved Groww URLs in `PRD.md`. No internal links or extra pages are loaded.

---

## 2. Locked Implementation Decisions

| Area | Decision |
|---|---|
| Language | Python 3.11 |
| Backend | FastAPI + Uvicorn |
| Frontend | Vanilla HTML/CSS/JS served by FastAPI |
| Loading | `requests` + `BeautifulSoup` |
| Chunking | `RecursiveCharacterTextSplitter` from `langchain-text-splitters` |
| Embedding | `all-MiniLM-L6-v2` via `sentence-transformers` |
| Vector DB | ChromaDB persistent client |
| LLM | Groq API, model `qwen/qwen3.8-27b` |
| Chunk size | 900 characters |
| Chunk overlap | 180 characters |
| Retrieval | Top-k = 4, cosine similarity |
| Streaming | Not implemented in v1; show a loading indicator |
| Session memory | None; each request is independent |
| Source freshness | `SOURCE_UPDATED_AT`, default ingestion date |
| Refusal education link | Official SEBI investor education page |
| PII persistence | None |

### 2.1 Approved source allowlist

```python
SOURCE_PAGES = [
    {
        "doc_id": "hdfc-mutual-funds-amc",
        "url": "https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
        "page_title": "HDFC Mutual Fund",
        "page_type": "amc",
        "scheme_name": None,
        "category": "AMC",
    },
    {
        "doc_id": "hdfc-large-cap-direct-growth",
        "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "page_title": "HDFC Large Cap Fund Direct Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC Large Cap Fund Direct Growth",
        "category": "Large Cap",
    },
    {
        "doc_id": "hdfc-flexi-cap-direct-growth",
        "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
        "page_title": "HDFC Flexi Cap Direct Plan Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC Flexi Cap Direct Plan Growth",
        "category": "Flexi Cap",
    },
    {
        "doc_id": "hdfc-elss-tax-saver-direct-growth",
        "url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
        "page_title": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
        "category": "ELSS",
    },
    {
        "doc_id": "hdfc-mid-cap-direct-growth",
        "url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
        "page_title": "HDFC Mid Cap Fund Direct Growth",
        "page_type": "scheme",
        "scheme_name": "HDFC Mid Cap Fund Direct Growth",
        "category": "Mid Cap",
    },
]
```

`APPROVED_URLS` is derived from this list and used by the loader and citation validator.

---

## 3. Initial Project Setup

### 3.1 Create the directory skeleton

```text
.
├── .env.example
├── requirements.txt
├── README.md
├── data/
│   ├── raw/
│   ├── chunks/
│   └── chroma/
├── ingestion/
│   ├── __init__.py
│   ├── loader.py
│   ├── chunker.py
│   ├── embedder.py
│   └── build_index.py
├── backend/
│   ├── __init__.py
│   ├── config.py
│   ├── models.py
│   ├── guardrails.py
│   ├── retriever.py
│   ├── llm_client.py
│   ├── response.py
│   └── main.py
├── frontend/
│   ├── index.html
│   ├── styles.css
│   └── app.js
└── tests/
    ├── test_loader.py
    ├── test_chunker.py
    ├── test_embedder.py
    ├── test_retriever.py
    ├── test_guardrails.py
    └── test_api.py
```

### 3.2 `requirements.txt`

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

### 3.3 `.env.example`

```env
GROQ_API_KEY=replace-me
GROQ_MODEL=qwen/qwen3.8-27b
EMBEDDING_MODEL=all-MiniLM-L6-v2
CHROMA_PATH=./data/chroma
CHROMA_COLLECTION=hdfc_mf_faq
TOP_K=4
CHUNK_SIZE=900
CHUNK_OVERLAP=180
SOURCE_UPDATED_AT=2026-12-06
APP_ENV=demo
```

### 3.4 Windows setup commands

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and add the Groq API key.

---

## 4. Shared Configuration

### 4.1 `backend/config.py`

Define all constants in one place:

```python
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CHUNKS_DIR = DATA_DIR / "chunks"
CHROMA_PATH = Path(os.getenv("CHROMA_PATH", DATA_DIR / "chroma"))
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "hdfc_mf_faq")

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

TOP_K = int(os.getenv("TOP_K", "4"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "900"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "180"))
SOURCE_UPDATED_AT = os.getenv("SOURCE_UPDATED_AT", "2026-12-06")

EDUCATION_URL = "https://investor.sebi.gov.in/"
MAX_MESSAGE_LENGTH = 500
MAX_DISTANCE = 1.2

SOURCE_PAGES = [...]  # from Section 2.1
APPROVED_URLS = {page["url"] for page in SOURCE_PAGES}
```

Create `data/raw`, `data/chunks`, and `data/chroma` at startup or in `build_index.py`.

---

## 5. Phase 1 — Loading

### 5.1 File: `ingestion/loader.py`

Responsibilities:
- Fetch only `SOURCE_PAGES`.
- Extract main content and preserve labels.
- Remove scripts, styles, navigation, footer, and boilerplate.
- Save one normalized JSON document per source.
- Produce an ingestion report.

### 5.2 Function contract

```python
def fetch_html(url: str) -> str: ...
def extract_main_text(html: str) -> str: ...
def load_page(page: dict) -> dict: ...
def load_all_pages() -> list[dict]: ...
def save_documents(documents: list[dict]) -> None: ...
```

### 5.3 Implementation notes

```python
import json
import requests
from bs4 import BeautifulSoup
from pathlib import Path

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; GrowwMFDemo/1.0)"
}

def fetch_html(url: str) -> str:
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.text

def extract_main_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "svg"]):
        tag.decompose()

    main = soup.find("main") or soup.find("article") or soup.body
    if main is None:
        return ""

    text = main.get_text("\n", strip=True)
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    return "\n".join(lines)
```

`load_page` adds metadata:

```python
def load_page(page: dict) -> dict:
    html = fetch_html(page["url"])
    text = extract_main_text(html)

    if len(text) < 200:
        raise ValueError(f"Extracted content too small for {page['url']}")

    return {
        "doc_id": page["doc_id"],
        "source_url": page["url"],
        "page_title": page["page_title"],
        "page_type": page["page_type"],
        "scheme_name": page["scheme_name"],
        "category": page["category"],
        "amc": "HDFC Mutual Fund",
        "ingested_at": SOURCE_UPDATED_AT,
        "text": text,
    }
```

### 5.4 Output

- `data/raw/{doc_id}.json`
- `data/raw/ingestion_report.json`

The report should include:
- `loaded`: list of `doc_id`
- `failed`: list of `{url, error}`
- `ingested_at`

### 5.5 Loader acceptance checks

- Exactly five source documents are attempted.
- No URL outside `APPROVED_URLS` is fetched.
- No links are followed.
- Empty extraction fails loudly.
- Each document contains `source_url` and `text`.
- Failure of one page is visible in the report.

---

## 6. Phase 2 — Chunking

### 6.1 File: `ingestion/chunker.py`

Use `RecursiveCharacterTextSplitter`:

```python
from langchain_text_splitters import RecursiveCharacterTextSplitter
from backend.config import CHUNK_SIZE, CHUNK_OVERLAP

splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    separators=["\n\n", "\n", ". ", " ", ""],
    length_function=len,
)
```

### 6.2 Function contract

```python
def chunk_document(doc: dict) -> list[dict]: ...
def chunk_all_documents() -> list[dict]: ...
def save_chunks(chunks: list[dict]) -> None: ...
```

### 6.3 Chunk record

```python
{
    "chunk_id": f"{doc['doc_id']}::{index:04d}",
    "doc_id": doc["doc_id"],
    "source_url": doc["source_url"],
    "page_title": doc["page_title"],
    "page_type": doc["page_type"],
    "scheme_name": doc["scheme_name"],
    "category": doc["category"],
    "chunk_index": index,
    "text": chunk_text,
    "ingested_at": doc["ingested_at"],
}
```

### 6.4 Implementation notes

- Read every `data/raw/*.json` except `ingestion_report.json`.
- Skip chunks shorter than 100 characters, or merge them with the previous chunk where practical.
- Preserve all parent metadata on every chunk.
- Save one JSON object per line to `data/chunks/chunks.jsonl`.

### 6.5 Chunking acceptance checks

- Every chunk has an approved `source_url`.
- Every chunk has `chunk_id`, `chunk_index`, and `text`.
- Chunk length is generally within 900 characters.
- Overlap is present between adjacent chunks.
- No chunk is attributed to the wrong scheme.

---

## 7. Phase 3 — Embedding

### 7.1 File: `ingestion/embedder.py`

Responsibilities:
- Load `all-MiniLM-L6-v2` once.
- Embed chunks in batches.
- Upsert into ChromaDB.
- Persist the collection.

### 7.2 Function contract

```python
def get_embedding_model() -> SentenceTransformer: ...
def get_chroma_collection():
    ...
def embed_chunks(chunks: list[dict]) -> None: ...
```

### 7.3 ChromaDB setup

```python
import chromadb

client = chromadb.PersistentClient(path=str(CHROMA_PATH))
collection = client.get_or_create_collection(
    name=CHROMA_COLLECTION,
    metadata={"hnsw:space": "cosine"},
)
```

### 7.4 Embedding and upsert

```python
model = SentenceTransformer(EMBEDDING_MODEL)

texts = [chunk["text"] for chunk in chunks]
embeddings = model.encode(
    texts,
    batch_size=32,
    show_progress_bar=True,
    normalize_embeddings=True,
).tolist()

ids = [chunk["chunk_id"] for chunk in chunks]
documents = texts
metadatas = [
    {
        "source_url": chunk["source_url"],
        "page_title": chunk["page_title"],
        "page_type": chunk["page_type"],
        "scheme_name": chunk["scheme_name"] or "",
        "category": chunk["category"],
        "chunk_index": chunk["chunk_index"],
        "ingested_at": chunk["ingested_at"],
        "doc_id": chunk["doc_id"],
    }
    for chunk in chunks
]

collection.upsert(
    ids=ids,
    documents=documents,
    metadatas=metadatas,
    embeddings=embeddings,
)
```

Chroma metadata values must be strings, numbers, or booleans. Use `""` for missing `scheme_name`.

### 7.5 File: `ingestion/build_index.py`

Orchestrates all offline stages:

```python
def main():
    documents = load_all_pages()
    save_documents(documents)

    chunks = chunk_all_documents()
    save_chunks(chunks)

    embed_chunks(chunks)
    print(f"Indexed {len(chunks)} chunks from {len(documents)} documents.")
```

Run:

```powershell
python -m ingestion.build_index
```

### 7.6 Embedding acceptance checks

- Embedding model loads successfully.
- Every chunk gets an embedding.
- Chroma collection count equals the number of chunks.
- Metadata includes `source_url`.
- Re-running the index does not duplicate records because `upsert` is used.
- Collection uses cosine space.

---

## 8. Phase 4 — Retrieval and Generation

### 8.1 File: `backend/retriever.py`

Responsibilities:
- Embed the query with the same model used for ingestion.
- Query ChromaDB for top-k chunks.
- Return chunks plus citation metadata.
- Handle empty results and optional scheme filtering.

### 8.2 Function contract

```python
def retrieve(query: str, top_k: int = TOP_K) -> list[dict]: ...
```

### 8.3 Implementation notes

```python
model = SentenceTransformer(EMBEDDING_MODEL)

query_embedding = model.encode(
    [query],
    normalize_embeddings=True,
).tolist()

results = collection.query(
    query_embeddings=query_embedding,
    n_results=top_k,
    include=["documents", "metadatas", "distances"],
)
```

Convert Chroma results into simple records:

```python
{
    "text": document,
    "source_url": metadata["source_url"],
    "page_title": metadata["page_title"],
    "scheme_name": metadata.get("scheme_name", ""),
    "category": metadata.get("category", ""),
    "distance": distance,
}
```

Optional scheme filter:
- Detect a scheme name or category in the query.
- Apply a Chroma `where` filter only when confidence is high.
- Otherwise search the full collection.

### 8.4 Context assembly

- Use up to `TOP_K` chunks.
- Sort by distance ascending.
- Remove exact duplicate texts.
- Format context as:

```text
[Source: HDFC Large Cap Fund Direct Growth | https://...]
<chunk text>

[Source: HDFC Mid Cap Fund Direct Growth | https://...]
<chunk text>
```

- Do not include unrelated chunks.
- If all results exceed `MAX_DISTANCE`, treat the query as missing context.

### 8.5 File: `backend/llm_client.py`

Use the Groq Python SDK:

```python
from groq import Groq
from backend.config import GROQ_API_KEY, GROQ_MODEL

client = Groq(api_key=GROQ_API_KEY)

def generate_answer(question: str, context: str) -> str:
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        temperature=0.1,
        max_tokens=300,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Context:\n{context}\n\nQuestion: {question}",
            },
        ],
    )
    return response.choices[0].message.content.strip()
```

### 8.6 System prompt

```text
You are a facts-only mutual fund FAQ assistant for selected HDFC Mutual Fund schemes.

Rules:
1. Use only the provided context.
2. Answer factual questions only.
3. Keep the answer to three sentences or fewer.
4. Include exactly one source URL from the provided context.
5. End with: Last updated from sources: {date}
6. Do not give investment advice, recommendations, buy/sell/hold guidance, portfolio advice, or performance comparisons.
7. If the answer is not in the context, say that it is not available in the approved sources and provide the closest approved source URL.
8. Never invent figures, URLs, dates, or scheme details.
9. Never ask for or repeat PAN, Aadhaar, account numbers, OTPs, email addresses, or phone numbers.
10. Do not compute or compare returns.
```

Pass `SOURCE_UPDATED_AT` into the prompt at runtime.

### 8.7 File: `backend/guardrails.py`

Implement pre-checks and post-checks.

#### PII detection

Use targeted patterns to avoid flagging ordinary numbers:

```python
import re

PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
AADHAAR_RE = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
OTP_RE = re.compile(r"\b(?:otp|one[- ]time password)\D{0,12}\d{4,8}\b", re.I)
ACCOUNT_RE = re.compile(r"\b(?:account|a/c)\D{0,12}\d{9,18}\b", re.I)
```

Return a privacy warning if any pattern matches. Do not log or echo the matched value.

#### Advice detection

```python
ADVICE_PATTERNS = [
    r"\bshould i\b",
    r"\bbuy\b",
    r"\bsell\b",
    r"\bhold\b",
    r"\brecommend\b",
    r"\bbetter\b",
    r"\bbest\b",
    r"\bportfolio\b",
    r"\ballocation\b",
    r"\bguaranteed\b",
    r"\bpredict\b",
    r"\bfuture returns\b",
    r"\bwhich fund\b",
    r"\bwhere should i invest\b",
    r"\bgood investment\b",
]
```

If matched, return the refusal template with `EDUCATION_URL`.

#### Input validation

- Reject empty or whitespace-only input.
- Reject input longer than `MAX_MESSAGE_LENGTH`.

### 8.8 File: `backend/response.py`

Responsibilities:
- Build factual responses.
- Build refusal responses.
- Build privacy-warning responses.
- Build fallback responses.
- Validate LLM output.

#### Response validation steps

1. Extract approved URLs from the answer.
2. Require exactly one approved citation.
3. Ensure the answer does not contain advice language.
4. Ensure the answer does not contain performance comparisons.
5. Ensure the answer is at most three sentences before the freshness line.
6. Ensure the freshness line is present; append it if missing.
7. If validation fails, return a safe fallback with a retrieved source URL.

#### Sentence counting

```python
def count_sentences(text: str) -> int:
    cleaned = re.sub(r"https?://\S+", "", text)
    parts = re.split(r"(?<=[.!?])\s+", cleaned.strip())
    return len([part for part in parts if part.strip()])
```

#### Fallback response

```text
I could not confirm that detail from the approved sources.
Relevant approved page: <source_url>
Last updated from sources: <date>
```

Do not invent an answer when context is missing.

### 8.9 Retrieval acceptance checks

- A scheme-specific question retrieves chunks from that scheme.
- The query embedding uses the same model as ingestion.
- Missing context produces a transparent fallback.
- Query text is not persisted.
- PII and advice checks run before retrieval.

---

## 9. Backend API Implementation

### 9.1 File: `backend/models.py`

```python
from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
    session_id: str | None = None

class Citation(BaseModel):
    title: str
    url: str

class ChatResponse(BaseModel):
    answer: str
    citation: Citation | None
    last_updated: str
    refused: bool
    type: str
```

### 9.2 File: `backend/main.py`

Routes:
- `POST /api/chat`
- `GET /api/health`
- `GET /api/meta`
- Static frontend mount

### 9.3 Chat request flow

```python
@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    message = request.message.strip()

    # 1. Input validation
    # 2. PII guardrail
    # 3. Advice guardrail
    # 4. Retrieval
    # 5. Context assembly
    # 6. LLM generation
    # 7. Response validation
    return response
```

Implementation order inside the handler:

1. Reject empty input.
2. Check PII; if found, return `privacy_warning`.
3. Check advice/opinion; if found, return `refusal`.
4. Run retrieval.
5. If no relevant chunks, return fallback with the closest approved URL.
6. Assemble context.
7. Call Groq.
8. Validate and format the answer.
9. Return the response.

### 9.4 Health endpoint

```python
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "vector_store": vector_store_status(),
        "embedding_model": embedding_status(),
        "llm_configured": bool(GROQ_API_KEY),
    }
```

Health should verify:
- ChromaDB path is reachable.
- Collection exists and has records.
- Embedding model can be loaded or is already loaded.
- Groq API key is configured.

### 9.5 Meta endpoint

Return the AMC name, three example questions, disclaimer, and source freshness date.

### 9.6 Static frontend

```python
from fastapi.staticfiles import StaticFiles

app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
```

Register API routes before mounting the static root.

### 9.7 API acceptance checks

- Valid factual question returns `type: "factual"` and one citation.
- Advice question returns `type: "refusal"` and an educational link.
- PII input returns `type: "privacy_warning"`.
- Oversized input returns a 422 validation error.
- Health endpoint reports vector store and model status.
- No raw user input is written to logs.

---

## 10. Phase 5 — Frontend Implementation

### 10.1 File: `frontend/index.html`

Required structure:

```html
<header>Groww Mutual Fund FAQ</header>

<main id="chat">
  <section id="welcome">
    <h1>Ask factual questions about selected HDFC Mutual Fund schemes</h1>
    <p class="note">Facts-only. No investment advice.</p>
    <div id="examples"></div>
  </section>

  <section id="messages" aria-live="polite"></section>
</main>

<footer>
  <form id="chat-form">
    <input id="question" maxlength="500" placeholder="Ask a factual question..." />
    <button type="submit">Send</button>
  </form>
  <p class="disclaimer">
    Facts-only. No investment advice. Answers are based on approved public
    Groww pages and include a source link.
  </p>
</footer>
```

### 10.2 File: `frontend/styles.css`

Requirements:
- Chat transcript above.
- Input fixed at the bottom.
- Responsive on mobile and desktop.
- Clear citation link styling.
- Distinct user and assistant bubbles.
- Visible disclaimer.
- Minimal, professional Groww-like visual tone.
- No external branding assets required for the demo.

Suggested layout:

```css
body {
  display: flex;
  flex-direction: column;
  height: 100vh;
  margin: 0;
}

main {
  flex: 1;
  overflow-y: auto;
}

footer {
  position: sticky;
  bottom: 0;
}
```

### 10.3 File: `frontend/app.js`

Responsibilities:
- Fetch `/api/meta` on load.
- Render example questions.
- Submit questions to `/api/chat`.
- Append user and assistant messages.
- Render one citation link.
- Render the freshness line.
- Show a loading indicator.
- Handle errors and empty input.

### 10.4 Client behavior

```js
async function ask(question) {
  appendUserMessage(question);
  showLoading();

  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: question }),
  });

  const data = await response.json();
  hideLoading();
  appendAssistantMessage(data);
}
```

### 10.5 Rendering rules

- Assistant answer text is rendered as text, not raw HTML.
- Citation is rendered as a safe anchor with `target="_blank"` and `rel="noopener noreferrer"`.
- Refusal responses use a neutral informational style.
- Privacy warnings use a caution style.
- The disclaimer remains visible at all times.

### 10.6 Frontend acceptance checks

- Welcome line is visible.
- Exactly three example questions are visible and clickable.
- Input is at the bottom.
- Answers appear above the input.
- Each factual answer shows one clickable citation.
- Disclaimer is visible.
- Empty input does not submit.
- Loading state appears while waiting.
- No PII fields exist in the UI.

---

## 11. Implementation Order and Milestones

### Milestone 1 — Loading
Tasks:
1. Create `backend/config.py` with source list.
2. Implement `ingestion/loader.py`.
3. Run the loader.
4. Inspect raw JSON and ingestion report.

Exit criteria:
- Five documents loaded, or failures explicitly reported.
- No extra URLs fetched.

### Milestone 2 — Chunking
Tasks:
1. Implement `ingestion/chunker.py`.
2. Generate `chunks.jsonl`.
3. Inspect sample chunks for metadata and overlap.

Exit criteria:
- Chunks preserve source metadata.
- Chunk sizes are reasonable.
- No wrong-scheme attribution.

### Milestone 3 — Embedding
Tasks:
1. Implement `ingestion/embedder.py`.
2. Implement `ingestion/build_index.py`.
3. Build the ChromaDB index.
4. Verify collection count.

Exit criteria:
- Collection populated.
- Embeddings stored with metadata.
- Rebuild is idempotent.

### Milestone 4 — Retrieval and generation
Tasks:
1. Implement `backend/retriever.py`.
2. Implement `backend/guardrails.py`.
3. Implement `backend/llm_client.py`.
4. Implement `backend/response.py`.
5. Implement `backend/models.py`.
6. Implement `backend/main.py`.
7. Test factual, refusal, PII, and fallback paths.

Exit criteria:
- End-to-end question returns a grounded, cited answer.
- Advice and PII paths are safe.
- Missing context falls back transparently.

### Milestone 5 — UI
Tasks:
1. Build `frontend/index.html`.
2. Build `frontend/styles.css`.
3. Build `frontend/app.js`.
4. Connect the UI to `/api/chat` and `/api/meta`.
5. Verify chat layout, examples, citation, and disclaimer.

Exit criteria:
- Working demo UI.
- Input at bottom.
- Three example questions.
- One citation per answer.
- Disclaimer visible.

---

## 12. Local Runbook

### 12.1 Build the index

```powershell
.\.venv\Scripts\Activate.ps1
python -m ingestion.build_index
```

### 12.2 Start the server

```powershell
uvicorn backend.main:app --reload --port 8000
```

### 12.3 Open the app

```text
http://localhost:8000
```

### 12.4 Verify health

```powershell
Invoke-RestMethod http://localhost:8000/api/health
```

### 12.5 Test a factual query

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/chat `
  -ContentType "application/json" `
  -Body '{"message":"What is the exit load for HDFC Mid Cap Fund Direct Growth?"}'
```

### 12.6 Test a refusal query

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/chat `
  -ContentType "application/json" `
  -Body '{"message":"Should I buy HDFC Mid Cap Fund now?"}'
```

### 12.7 Test PII handling

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/api/chat `
  -ContentType "application/json" `
  -Body '{"message":"My email is test@example.com"}'
```

Expected: privacy warning, no storage of the input.

---

## 13. Testing Implementation

### 13.1 `tests/test_loader.py`
- Mock `requests.get`.
- Assert only allowlisted URLs are requested.
- Assert empty extraction raises an error.
- Assert metadata fields are present.

### 13.2 `tests/test_chunker.py`
- Build a synthetic document.
- Assert chunk metadata inheritance.
- Assert chunk sizes and overlap behavior.
- Assert chunk IDs are unique.

### 13.3 `tests/test_embedder.py`
- Use a tiny chunk list.
- Assert embeddings have the expected dimension.
- Assert Chroma upsert receives IDs and metadata.
- Mock the model in unit tests to keep them fast.

### 13.4 `tests/test_retriever.py`
- Mock the Chroma query result.
- Assert returned records include `source_url`.
- Assert top-k is respected.
- Assert empty results are handled.

### 13.5 `tests/test_guardrails.py`
- Email, phone, PAN-like, Aadhaar-like, and OTP-like inputs trigger privacy warnings.
- "Should I buy...?", "Which fund is better...?", and "Recommend a fund" trigger refusal.
- Factual queries like "What is the expense ratio?" do not trigger refusal.
- Oversized input is rejected.

### 13.6 `tests/test_api.py`
- Factual question returns `type: "factual"`.
- Refusal returns `type: "refusal"`.
- PII returns `type: "privacy_warning"`.
- Missing context returns a fallback.
- Response contains the freshness line.
- Response contains exactly one approved citation.

Run:

```powershell
pytest -q
```

---

## 14. Demo Script

Use this sequence for the final demo:

1. Show the welcome screen, three example questions, and the disclaimer.
2. Ask: **"What is the expense ratio of HDFC Large Cap Fund Direct Growth?"**
   - Show the factual answer and one citation.
3. Ask: **"What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?"**
   - Show the ELSS citation.
4. Ask: **"What is the exit load for HDFC Mid Cap Fund Direct Growth?"**
   - Show the Mid Cap citation.
5. Ask: **"Should I buy HDFC Mid Cap Fund now?"**
   - Show the polite refusal and educational link.
6. Paste an email address or phone number.
   - Show the privacy warning.
7. Ask an out-of-scope question.
   - Show the transparent fallback with the closest approved page.

---

## 15. Security and Privacy Checklist

- [ ] API key exists only in `.env` and is never sent to the browser.
- [ ] `.env` is not committed.
- [ ] No PAN, Aadhaar, account number, OTP, email, or phone number is stored.
- [ ] Raw user input is not logged by default.
- [ ] Citation URLs are checked against `APPROVED_URLS`.
- [ ] Input length is capped on both client and server.
- [ ] Frontend renders answer text as text, not HTML.
- [ ] External links use `rel="noopener noreferrer"`.
- [ ] CORS is restricted to the demo origin.
- [ ] ChromaDB is not exposed directly to the browser.

---

## 16. Error Handling Implementation

| Error | Implementation |
|---|---|
| Page fetch failure | Catch in loader, add to ingestion report, continue or stop based on command flag |
| Empty page extraction | Raise `ValueError` with the URL |
| Missing raw files | `chunk_all_documents` fails with a clear message |
| Empty chunk set | `build_index.py` exits before embedding |
| Chroma unavailable | Health check reports failure; chat endpoint returns 503 |
| Embedding model unavailable | Health check reports failure; startup or endpoint fails clearly |
| No retrieval results | Return fallback with closest approved source |
| Groq API failure | Return safe fallback; log status code only |
| Invalid LLM citation | Replace with safe fallback |
| Multiple citations | Normalize to one or use fallback |
| PII detected | Privacy warning; no logging of the raw message |
| Oversized request | FastAPI 422 validation error |

---

## 17. Final Acceptance Checklist

- [ ] Only the five approved URLs are loaded and cited.
- [ ] No internal links or extra pages are scraped.
- [ ] Loading, chunking, embedding, and retrieval are separate modules.
- [ ] `all-MiniLM-L6-v2` is used for both chunk and query embeddings.
- [ ] ChromaDB stores text, vectors, and citation metadata.
- [ ] Factual answers are grounded in retrieved context.
- [ ] Every factual answer includes exactly one approved citation.
- [ ] Every answer is three sentences or fewer, excluding the freshness line.
- [ ] Every answer includes `Last updated from sources: <date>`.
- [ ] Advice and portfolio questions are refused with an educational link.
- [ ] Performance/return questions do not produce comparisons or predictions.
- [ ] PII inputs receive a privacy warning and are not stored.
- [ ] UI has a welcome line, three example questions, and the disclaimer.
- [ ] UI has messages at the top and the input at the bottom.
- [ ] Citation links are clickable.
- [ ] Health and meta endpoints work.
- [ ] `pytest -q` passes.

---

## 18. Troubleshooting

### Collection is empty
Run `python -m ingestion.build_index` and check the ingestion report.

### Chroma dimension mismatch
Delete `data/chroma`, rebuild the index, and ensure the same embedding model is used for ingestion and retrieval.

### Page extraction returns little text
Inspect the saved raw JSON. The page may render key facts client-side. Do not add unauthorized pages; adjust extraction or report the limitation.

### Groq 401 or 403
Check `GROQ_API_KEY` in `.env` and restart the server.

### Model download is slow
The first `all-MiniLM-L6-v2` load downloads model files. Allow it to complete, then rerun.

### Answer lacks a citation
Check response validation logs. The fallback should replace invalid output.

### Windows console encoding issues
Use UTF-8 when reading/writing JSON and avoid printing raw page text to the console.

---

## 19. Demo Limitations

- No user accounts, history, or personalization.
- No streaming responses.
- No performance analytics or return comparisons.
- No live re-ingestion scheduler.
- No production-grade rate limiting or monitoring.
- The corpus is intentionally limited to five public pages.
