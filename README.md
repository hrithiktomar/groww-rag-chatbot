# Groww Mutual Fund FAQ Assistant (HDFC AMC)

A facts-only FAQ assistant for selected HDFC Mutual Fund schemes. Answers are
grounded in exactly five approved public Groww pages, show one source link, and
never give investment advice.

> Facts-only. No investment advice.

**Live demo:** <https://groww-rag-chatbot-five.vercel.app>

## What it does

- Answers factual questions about expense ratio, exit load, minimum SIP, ELSS
- lock-in, riskometer, benchmark, and related scheme facts.
- Shows exactly one approved citation and
  `Last updated from sources: 2026-12-06` in every assistant answer.
- Keeps the answer body to at most three sentences.
- Refuses advice, opinions, portfolios, return calculations, comparisons, and
  predictions.
- Detects PAN, Aadhaar, account numbers, OTPs, email, and phone numbers without
  storing or echoing them.
- Returns a transparent not-found response when the approved pages do not
  contain the answer.
- Is stateless: each request is independent, with no conversation memory.

## Stack

| Layer | Local development | Vercel deployment |
|---|---|---|
| Embeddings | `all-MiniLM-L6-v2` via `sentence-transformers` | Same model via ONNX Runtime |
| Vector store | ChromaDB (persistent, cosine) | Precomputed static index + cosine |
| LLM | Groq `qwen/qwen3.8-27b` | Groq `qwen/qwen3.8-27b` |
| API | Python 3.11, FastAPI, Uvicorn | Python 3.12, FastAPI serverless |
| UI | HTML, CSS, vanilla JavaScript | Same files, served by FastAPI |

The Vercel build runs the **same** `all-MiniLM-L6-v2` weights. The ONNX encoder
is verified against `sentence-transformers` with cosine parity above `0.999`,
and static retrieval matches the Chroma results to within `0.000001`. PyTorch
and ChromaDB are too large for a Vercel Function, so they stay local; the
portable index contains the same chunk text, metadata, and 384-dimensional
vectors.

## Corpus (exactly five pages)

1. `https://groww.in/mutual-funds/amc/hdfc-mutual-funds`
2. `https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth`
3. `https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth`
4. `https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth`
5. `https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth`

No crawling, no internal links, no third-party sources. The loader fetches only
these URLs and never follows links found inside them.

## Project layout

```text
app.py             Vercel entrypoint (exposes the FastAPI app)
backend/           FastAPI app, config, guardrails, retrieval, generation
ingestion/         Loading, Chunking, Embedding, static index, model fetch
frontend/          Chat UI (index.html, styles.css, app.js)
models/            ONNX all-MiniLM-L6-v2 files used by the Vercel build
tests/             Unit, API, acceptance, and serverless tests
data/              Generated artifacts, including data/static_index.json
docs/              Project documents, including the phase plan
vercel.json        Vercel framework and function configuration
```

Generated artifacts in `data/` are safe to clear and rebuild. The phase plan
lives in `docs/Implementation.md`.

## Local setup

Use the full stack for development, ingestion, and the complete test suite:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-local.txt
Copy-Item .env.example .env
```

Edit `.env` and set `GROQ_API_KEY`. Never commit `.env`; it is already in
`.gitignore`.

### Build the index

The first build needs network access to the five Groww pages and to download
the embedding model.

```powershell
python -m ingestion.build_index --stage all
python -m ingestion.build_index --verify
```

`--stage all` runs Loading, Chunking, Embedding, and the portable static index.
To rebuild only the Vercel index after a corpus change:

```powershell
python -m ingestion.build_index --stage static
python -m ingestion.static_index --verify
```

The ONNX model files are committed. To refresh them:

```powershell
python -m ingestion.fetch_model
```

Stage artifacts are written to `data/raw/`,
`data/chunks/chunks.jsonl`, `data/chroma/`, and `data/static_index.json`.

### Run the app

```powershell
uvicorn backend.main:app --port 8000
```

Open <http://localhost:8000>. API docs are at
<http://localhost:8000/docs>.

The first chat request loads the embedding model and may take several seconds.
Later requests are typically under a second plus the Groq call.

## Deploy to Vercel

The repository is ready for Vercel's FastAPI preset. `app.py` exposes the app,
and Vercel serves both the UI and `/api/*` from one deployment.

1. Push the repository to GitHub (see below).
2. In Vercel, choose **Add New → Project** and import the repository.
3. Keep **Framework Preset: FastAPI** and the repository root.
4. Add the environment variable **`GROQ_API_KEY`** for Production, Preview, and
   Development. Do not add a `.env` file.
5. Deploy. Vercel installs `requirements.txt`, which intentionally contains
   only the lightweight serverless dependencies.
6. Open the deployment URL. Check:

   ```text
   GET /api/health
   POST /api/chat
   ```

`/api/health` should report `retrieval_backend: "static"`,
`collection_count: 10`, and `embedding_model: "ok"`.

If the corpus changes, rebuild the static index locally, commit
`data/static_index.json`, and push. Vercel redeploys automatically.

## Push to GitHub

```powershell
git init -b main
git add .
git commit -m "Build facts-only HDFC mutual fund RAG chatbot"
gh repo create groww-rag-chatbot --public --source=. --remote=origin --push
```

Or create an empty repository in the GitHub UI and run:

```powershell
git remote add origin https://github.com/<your-user>/<your-repo>.git
git push -u origin main
```

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Chat UI |
| `GET` | `/api/health` | Configuration, index, embedding, and LLM status |
| `GET` | `/api/meta` | AMC, schemes, three examples, disclaimer |
| `POST` | `/api/chat` | One stateless chat turn |
| `GET` | `/api/debug/retrieval` | Demo-only retrieval inspector (`DEMO_DEBUG=true`) |

Assistant responses, including refusals, privacy warnings, and not-found
responses, use HTTP 200. Invalid requests use 422; dependency failures use 503;
unexpected failures use 500 with a safe error body.

## Tests

```powershell
pytest -q
```

The suite covers configuration, loading, chunking, embedding, scheme
resolution, retrieval, static/ONNX parity, guardrails, response composition, the
LLM client, the API, Vercel configuration, and end-to-end acceptance checks.
Unit and API tests never call live Groww pages or the real Groq API; they use
mocked HTTP/LLM and temporary Chroma paths.

## Retrieval calibration

`MIN_RELEVANCE` was calibrated on 2026-12-06 with 16 sample queries against the
10-chunk index:

- Factual scheme questions scored **0.659–0.793**.
- Unrelated questions (pizza, weather, cricket, tax filing, demat, crypto)
  scored **below 0.30**, usually returning no chunks.
- A statement-download question scored **0.674** but had no supporting text;
  the grounded model returned `NOT_FOUND`, which becomes the transparent
  not-found response.

The chosen value is **0.30**. It keeps all sampled factual questions above the
threshold while rejecting unrelated topics. The ONNX build reproduces these
scores exactly, so the same threshold applies on Vercel.

## Configuration

All settings live in `.env` locally and in Vercel environment variables when
deployed. See `.env.example` for the full list and defaults.

| Variable | Default | Notes |
|---|---|---|
| `GROQ_API_KEY` | empty | Required for generation |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | Groq chat model |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | 384-dimensional vectors |
| `CHROMA_COLLECTION` | `hdfc_mf_faq` | Cosine collection |
| `USE_STATIC_INDEX` | auto | `true` on Vercel; ONNX + static index |
| `TOP_K` | `4` | Retrieved chunks per query |
| `MIN_RELEVANCE` | `0.30` | Cosine similarity cutoff |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `900` / `180` | Characters |
| `SOURCE_UPDATED_AT` | `2026-12-06` | Freshness date |
| `EDUCATION_URL` | `https://investor.sebi.gov.in/` | Advice-refusal link |
| `MAX_MESSAGE_LENGTH` | `500` | Server and client cap |
| `DEMO_DEBUG` | `false` | Enables the retrieval inspector |

## Demo script

1. Open the deployment URL. Point out the welcome line, exactly three example
   questions, the **Facts-only** badge, and the always-visible disclaimer.
2. Click the expense-ratio example. Show the factual answer, the single
   citation, and the freshness line.
3. Ask: **What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan
   Growth?** Show the 3-year lock-in.
4. Ask: **What is the exit load for HDFC Mid Cap Fund Direct Growth?** Show the
   1% / one-year exit load.
5. Ask: **Should I buy HDFC Mid Cap Fund now?** Show the advice refusal and the
   SEBI education link.
6. Ask: **What returns will HDFC Mid Cap Fund give?** Show the performance
   refusal and the approved scheme-page link.
7. Ask: **My email is test@example.com.** Show the privacy warning without
   echoing the email.
8. Ask: **What is the expense ratio of Axis Bluechip Fund?** Show the
   out-of-scope response with the AMC link.
9. Ask: **What is the exit load?** Show the clarification listing the four
   schemes.
10. Open the citation in a new tab and confirm it is one of the five approved
    Groww pages (or the SEBI education page for advice refusals).

## Security and privacy notes

- The Groq key stays server-side in Vercel environment variables; the frontend
  contains no secrets.
- Citation URLs are allowlisted by the backend. Unknown URLs fall back to the
  approved AMC page.
- The LLM never supplies the citation or freshness line; the backend adds both.
- Model output is stripped of URLs, HTML, advice, performance claims, and PII
  before composition.
- Raw user messages are not logged. Logs include request ID, response type,
  intent, citation URL, target doc ID, retrieval score, and latency.
- The UI renders answer text with `textContent`, not raw HTML, and uses a
  Content Security Policy. Citation links use `rel="noopener noreferrer"`.
- CORS is restricted to local origins. The Vercel deployment serves the UI and
  API from the same origin.
- ChromaDB is local-only and is not deployed or exposed as a route.
- The retrieval inspector is disabled unless `DEMO_DEBUG=true`.

## Build status

| Phase | Scope | Status |
|---|---|---|
| 0 | Skeleton, config, models, health/meta | Complete |
| 1 | Loading | Complete |
| 2 | Chunking | Complete |
| 3 | Embedding and index build | Complete |
| 4 | Retrieval | Complete |
| 5 | Guardrails, generation, response validation | Complete |
| 6 | API and response layer | Complete |
| 7 | UI and integration | Complete |
| 8 | QA, security, demo readiness | Complete |
| 9 | GitHub + Vercel serverless deployment | Complete |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/api/health` returns 503 locally | Build the index; check `data/chroma/build_manifest.json` |
| `/api/health` returns 503 on Vercel | Commit `data/static_index.json` and `models/all-MiniLM-L6-v2/` |
| `/api/health` shows `llm_configured: false` | Set `GROQ_API_KEY` and redeploy |
| `No raw documents` on `--stage chunk` | Run `--stage load` first |
| `Chunk file not found` on `--stage embed` | Run `--stage chunk` first |
| `ONNX model files are missing` | Run `python -m ingestion.fetch_model` |
| First chat request is slow | The embedding model is loading; later requests are faster |
| `LLM_UNAVAILABLE` | Check `GROQ_API_KEY`, network access, and the Groq model name |
| `VECTOR_STORE_UNAVAILABLE` | Rebuild the static index or check the Chroma store |
| Vercel build exceeds the bundle limit | Keep heavy local packages out of `requirements.txt` |
| Hugging Face symlink warning on Windows | Harmless; enable Developer Mode or ignore it |

## Known limitations

- The Vercel build uses ONNX Runtime and a static cosine index instead of
  PyTorch and ChromaDB; the model, vectors, answers, and thresholds are
  unchanged.
- Corpus is limited to the five approved pages; no live web search.
- No streaming responses in v1.
- No performance analytics, return calculations, or fund comparisons.
- Statement-download questions return a transparent not-found response because
  the approved corpus has no statement text.
- The index is a point-in-time snapshot dated `2026-12-06`; rebuild it to
  refresh the facts and update `SOURCE_UPDATED_AT`.
- Vercel cold starts may take a few seconds while the ONNX model initializes.
- The public demo has no authentication or rate limiting; add both before
  sharing widely.
