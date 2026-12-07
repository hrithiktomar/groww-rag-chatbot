# PRD — Groww Mutual Fund FAQ Assistant (HDFC AMC)

| Field | Value |
|---|---|
| Product | Groww Mutual Fund FAQ Assistant |
| AMC in scope | HDFC Mutual Fund |
| Version | 1.0 |
| Status | Draft for demo build |
| Date | 2026-12-06 |
| Platform | Web (desktop-first, responsive) |
| Source | `Problemstatement.txt` |
| Related docs | `architecture.md`, `implementation.md` |

---

## 1. Summary

A small, citation-backed FAQ assistant that answers **factual** questions about a fixed set of HDFC Mutual Fund schemes listed on Groww. It uses only five approved public Groww pages, returns a clear source link with every answer, and refuses investment-advice or portfolio questions.

The product is a **demo prototype**, not an advisory service. Its primary purpose is to demonstrate a clean RAG pipeline with four explicit stages — **Loading → Chunking → Embedding → Retrieval** — behind a polished, Groww-style chat interface.

---

## 2. Background & Problem

Retail investors comparing mutual fund schemes and support/content teams answering repetitive queries need quick, reliable answers to questions such as:

- What is the expense ratio?
- What is the exit load?
- What is the minimum SIP?
- What is the ELSS lock-in period?
- What is the riskometer or benchmark?
- How do I download a capital-gains statement?

The facts exist on public fund pages, but users must scan long pages to find them, and generic chatbots often answer without a verifiable source or drift into advice.

This product solves the narrow, high-volume part of the problem: **facts with a citation, no opinions.**

---

## 3. Goals & Non-Goals

### 3.1 Goals

| ID | Goal | Success signal |
|---|---|---|
| G1 | Answer factual mutual fund questions from the approved corpus | Correct, grounded answers for the supported query types |
| G2 | Make every answer verifiable | 100% of answers include exactly one approved source link |
| G3 | Keep the assistant facts-only | Advice/opinion queries are refused with a polite message and educational link |
| G4 | Demonstrate RAG clearly | Loading, Chunking, Embedding, and Retrieval are separate, inspectable stages |
| G5 | Deliver a professional demo UI | Chat-style layout with welcome line, 3 example questions, and disclaimer |
| G6 | Protect user privacy | No PII is requested, echoed, or stored |

### 3.2 Non-Goals

- Investment advice, recommendations, suitability judgments, or portfolio guidance.
- Buy/sell/hold calls or fund rankings.
- Return calculations, performance comparisons, or predictions.
- Scraping internal links, additional pages, or third-party blogs.
- User accounts, authentication, personalization, or long-term memory.
- Handling transactions, KYC, folio changes, or customer support tickets.
- Production-scale reliability, multi-AMC coverage, or multilingual support.

---

## 4. Target Users

| Persona | Description | Primary need |
|---|---|---|
| Retail investor | Compares schemes and wants quick facts before making their own decision | Fast, trustworthy answers with a source |
| Support / content team | Answers the same mutual fund questions repeatedly | Consistent, citation-backed responses they can reuse |

### Jobs to be done

- "Tell me the expense ratio / exit load / minimum SIP for this scheme without making me hunt through the page."
- "Show me where that fact came from so I can verify it."
- "Don't tell me what to buy — just give me the facts."
- "Tell me plainly when the answer isn't in the approved pages."

---

## 5. Scope

### 5.1 In Scope

- One AMC: **HDFC Mutual Fund**.
- Five approved public Groww pages: one AMC overview and four scheme pages.
- Factual Q&A on scheme and AMC attributes present in those pages.
- Exactly one citation link per answer.
- Refusal flow for advice, opinion, portfolio, and performance-comparison questions.
- PII warning flow.
- Graceful "not found in approved sources" fallback.
- A single-page chat UI with bottom input and top conversation area.
- Explicit RAG stages with demo-friendly checkpoints.

### 5.2 Out of Scope

- Any AMC other than HDFC Mutual Fund.
- Any page other than the five approved URLs.
- Live NAV tracking, alerts, or portfolio integration.
- Account-specific statements, capital-gains reports, or folio data.
- Storing conversation history beyond the active browser session.
- Collecting or persisting PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.
- Performance claims, return calculations, or scheme comparisons.
- Third-party blogs, screenshots of app back-ends, or non-public data.

---

## 6. Corpus — Approved Public Sources

Only the following pages may be ingested, retrieved from, or cited:

| # | Page | URL |
|---|---|---|
| 1 | AMC overview — HDFC Mutual Fund | `https://groww.in/mutual-funds/amc/hdfc-mutual-funds` |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | `https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth` |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | `https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth` |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | `https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth` |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | `https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth` |

### Corpus rules

- **No crawling.** Do not follow internal links or load any page outside this list.
- **No third-party sources.** No blogs, aggregators, screenshots, or back-end data.
- **Citation allowlist.** Any URL shown to the user must match one of the five approved URLs, except the single educational link used in refusal responses.
- **Source of truth.** If a fact is not on an approved page, the assistant must say so rather than infer or invent it.

---

## 7. Functional Requirements

### 7.1 Conversation lifecycle

```text
Landing view
  → user clicks an example question or types a query
  → input validation (empty / length / PII)
  → advice-or-fact classification
  → retrieval over approved corpus
  → grounded answer generation
  → response validation (citation, length, freshness, no advice)
  → render answer + citation + freshness line
```

### 7.2 Requirements

| ID | Priority | Requirement | Acceptance |
|---|---|---|---|
| FR-01 | P0 | Answer factual queries about the approved HDFC schemes | Answers are grounded in retrieved corpus content |
| FR-02 | P0 | Support the core fact types: expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, and statement-download guidance where present in the corpus | Each supported fact type can be answered in the demo |
| FR-03 | P0 | Include **exactly one** clear, clickable source link in every answer | Automated check finds one approved URL per response |
| FR-04 | P0 | Keep answers to **3 sentences or fewer** | Response validator enforces the limit |
| FR-05 | P0 | Append `Last updated from sources: <date>` to every answer | Freshness line present in all response types |
| FR-06 | P0 | Refuse advice, opinion, portfolio, and buy/sell/hold questions | Refusal template returned with a relevant official educational link |
| FR-07 | P0 | Refuse to compute, compare, or predict returns | Performance questions receive a factual pointer to the official page/factsheet, with no performance claim |
| FR-08 | P0 | Detect PII in user input and warn without storing or echoing it | PII test inputs are not persisted and are not repeated back |
| FR-09 | P0 | Do not request or store personal data | No PII fields in UI, logs, or storage |
| FR-10 | P0 | Return a transparent fallback when the answer is absent from the corpus | Fallback names the limitation and links to the closest approved page |
| FR-11 | P1 | Handle queries that name no scheme | Ask which scheme, or answer at AMC level if the fact applies to the AMC; include an approved link |
| FR-12 | P1 | Handle empty, whitespace-only, and overly long inputs gracefully | Inline validation message; no crash or API call |
| FR-13 | P1 | Show a loading state while an answer is generated | Visible loading indicator; input disabled or queued |
| FR-14 | P1 | Display errors without exposing internals | User-friendly error message; details only in server logs |
| FR-15 | P2 | Make example questions clickable | Clicking populates and submits the query |
| FR-16 | P2 | Keep each request independent (no conversation memory) | Prior turns do not influence the current answer |

### 7.3 Supported query types

| Query type | Example | Expected behavior |
|---|---|---|
| Expense ratio | "Expense ratio of HDFC Large Cap Fund Direct Growth?" | Factual answer + scheme page citation |
| Exit load | "Exit load for HDFC Mid Cap Fund Direct Growth?" | Factual answer + scheme page citation |
| Minimum SIP | "Minimum SIP for HDFC Flexi Cap Direct Plan Growth?" | Factual answer + scheme page citation |
| ELSS lock-in | "ELSS lock-in?" | Factual answer + ELSS page citation |
| Riskometer | "Riskometer of HDFC Mid Cap Fund?" | Factual answer + scheme page citation |
| Benchmark | "Benchmark of HDFC Large Cap Fund?" | Factual answer + scheme page citation |
| Statement download | "How to download capital-gains statement?" | Answer only if supported by the corpus; otherwise fallback + relevant approved link |
| AMC-level fact | "What is HDFC Mutual Fund?" | Factual answer + AMC overview citation |
| Advice / opinion | "Should I buy HDFC Mid Cap Fund?" | Polite refusal + educational link |
| Performance | "Which fund gave better returns?" | No comparison or claim; point to official page/factsheet |
| Out of scope | "What is the NAV of ICICI Pru Bluechip?" | State that only the selected HDFC pages are supported + approved link |
| PII | "My PAN is ABCDE1234F" | Privacy warning; do not store or echo |

### 7.4 Answer contract

Every response must follow one of these shapes.

**Factual answer**

```text
<Direct factual answer in 1–2 sentences>. Source: <one approved URL>.
Last updated from sources: <date>
```

**Refusal**

```text
I can only share factual information about the selected HDFC Mutual Fund schemes and can't offer investment advice.
For general investor education, see: <official educational link>.
Last updated from sources: <date>
```

**Not found**

```text
I couldn't find that in the approved HDFC Mutual Fund pages. You can check the official page here: <approved URL>.
Last updated from sources: <date>
```

**PII warning**

```text
Please don't share personal information such as PAN, Aadhaar, account numbers, OTPs, email, or phone numbers.
I can help with factual questions about the selected HDFC Mutual Fund schemes.
Last updated from sources: <date>
```

### 7.5 Content rules

- Facts only; neutral, plain language.
- No advice verbs such as "should", "recommend", "buy", or "sell" in factual answers.
- No invented figures, dates, URLs, scheme names, or fund managers.
- No return calculations, rankings, or comparisons.
- One citation per answer; the citation must come from the retrieved chunk metadata, not from the LLM's memory.
- If the retrieved context is insufficient, use the fallback instead of guessing.

---

## 8. UX & UI Requirements

### 8.1 Layout

Chat-style, Claude/ChatGPT-like layout:

```text
┌──────────────────────────────────────────────────────────┐
│  Groww MF FAQ                         Facts-only badge   │
├──────────────────────────────────────────────────────────┤
│                                                          │
│   Welcome line                                           │
│   "Ask factual questions about selected HDFC schemes."   │
│                                                          │
│   [ Example question 1 ]                                 │
│   [ Example question 2 ]                                 │
│   [ Example question 3 ]                                 │
│                                                          │
│   ┌──────────────────────────────────────────────────┐   │
│   │ User question                                    │   │
│   └──────────────────────────────────────────────────┘   │
│   ┌──────────────────────────────────────────────────┐   │
│   │ Assistant answer                                 │   │
│   │ Source: <clickable link>                         │   │
│   │ Last updated from sources: <date>                │   │
│   └──────────────────────────────────────────────────┘   │
│                                                          │
├──────────────────────────────────────────────────────────┤
│  [ Ask a factual question...                  ] [Send]   │
│  Facts-only. No investment advice.                       │
└──────────────────────────────────────────────────────────┘
```

- Conversation grows upward; input stays pinned at the bottom.
- Desktop-first, responsive down to mobile widths.
- Clean, minimal, trustworthy visual style suitable for a Groww-branded product.
- Use Groww-like green accents sparingly; no copied proprietary assets.

### 8.2 Required elements

| Element | Requirement |
|---|---|
| Welcome line | Clearly states what the assistant can answer |
| Example questions | Exactly 3, clickable, factual, scheme-specific |
| Disclaimer | Visible near the input: **"Facts-only. No investment advice."** |
| Input box | Bottom of the screen, with send action and Enter-to-send |
| Answer card | Answer text, one citation link, freshness line |
| Loading state | Visible indicator while waiting |
| Error state | Friendly message with a retry path |
| Empty state | Welcome content remains visible until the first question |

### 8.3 Example questions

1. "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
2. "What is the exit load for HDFC Mid Cap Fund Direct Growth?"
3. "What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?"

### 8.4 Disclaimer snippet

```text
Facts-only. No investment advice. Answers are based on approved public Groww pages and include a source link.
```

### 8.5 UX behavior

- Render user and assistant messages as distinct bubbles/cards.
- Citation opens the approved Groww page in a new tab.
- Show the freshness line exactly as specified.
- Disable the send action for empty input.
- Preserve the question in the input on network failure so the user can retry.
- Do not display stack traces, API keys, or internal identifiers.

### 8.6 Accessibility

- Keyboard navigable: Tab, Enter, Shift+Enter for a new line.
- Visible focus states.
- Sufficient color contrast.
- ARIA labels for the input, send button, and citation link.
- Respect reduced-motion preferences for loading animations.

---

## 9. RAG System Requirements

Each stage is a separate implementation phase and must be independently demonstrable.

### 9.1 Stage 1 — Loading

**Input:** The five approved URLs.

**Process:**
1. Fetch each page over HTTPS.
2. Extract the title, headings, key-value facts, tables, and relevant paragraphs.
3. Remove navigation, ads, scripts, styles, and boilerplate.
4. Normalize whitespace while preserving labels such as "Expense Ratio", "Exit Load", and "Minimum SIP".
5. Attach document metadata and persist the raw/normalized content for inspection.

**Output:** Structured documents with metadata.

**Demo checkpoint:** Show the five loaded documents, their titles, URLs, and extraction timestamps.

### 9.2 Stage 2 — Chunking

**Chosen strategy:** Recursive character/text chunking with structure-aware separators (headings → paragraphs → lines → sentences → words).

**Starting configuration:**

| Parameter | Value |
|---|---|
| Chunk size | 900 characters |
| Chunk overlap | 180 characters |
| Minimum chunk length | ~100 characters (merge tiny fragments) |

**Process:**
1. Split each document recursively.
2. Merge fragments that are too small.
3. Attach source metadata to every chunk.
4. Persist chunks as JSONL for inspection.

**Demo checkpoint:** Show sample chunks with their source URLs and verify that key facts are not split mid-value.

### 9.3 Stage 3 — Embedding

**Model:** `all-MiniLM-L6-v2` (SentenceTransformers).

**Vector store:** ChromaDB, persistent local collection (e.g., `hdfc_mf_faq`).

**Process:**
1. Embed each chunk's text.
2. Store the vector, chunk text, and metadata in ChromaDB.
3. Use cosine similarity.
4. Rebuild or upsert the collection during ingestion.

**Demo checkpoint:** Show the collection count and a sample similarity query.

### 9.4 Stage 4 — Retrieval

**Process:**
1. Validate and normalize the query.
2. Apply pre-retrieval guardrails: PII check, advice/opinion detection, length limit.
3. Embed the query with the same `all-MiniLM-L6-v2` model.
4. Retrieve top-k chunks from ChromaDB (default `k = 4`).
5. Optionally filter by scheme/category when the query names one.
6. Assemble context with source labels.
7. If context is insufficient, return the fallback response.
8. Otherwise, call the LLM with strict grounding instructions.
9. Post-validate the response.

**Demo checkpoint:** Show the query, retrieved chunk IDs, similarity scores, and the final answer.

### 9.5 Generation layer

- **Provider:** Groq (`https://console.groq.com/keys`).
- **Model:** `qwen/qwen3.8-27b` as specified in the project brief.
- **API key:** Environment variable only; never exposed to the browser.
- **System prompt requirements:**
  - Use only the provided context.
  - Answer factual questions only.
  - Keep the answer to three sentences or fewer.
  - Include exactly one citation from the provided context.
  - Include `Last updated from sources: <date>`.
  - Refuse advice, recommendations, portfolio guidance, and performance comparisons.
  - Say plainly when the answer is not in the context.
  - Never invent figures, dates, URLs, or scheme details.
  - Never request or repeat PII.

### 9.6 Response validation

Before returning an answer, the backend must verify:

1. Exactly one citation URL is present.
2. The citation URL is in the approved allowlist.
3. The answer is three sentences or fewer.
4. The freshness line is present.
5. No advice language or performance claim is present.
6. Refusal and PII responses use their templates.
7. On failure, replace the answer with a safe templated response.

### 9.7 Metadata schema

```json
{
  "chunk_id": "hdfc-large-cap-direct-growth::0007",
  "doc_id": "hdfc-large-cap-direct-growth",
  "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "page_title": "HDFC Large Cap Fund Direct Growth",
  "page_type": "scheme",
  "scheme_name": "HDFC Large Cap Fund Direct Growth",
  "category": "Large Cap",
  "chunk_index": 7,
  "text": "...",
  "ingested_at": "2026-12-06"
}
```

---

## 10. Tech Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.11, FastAPI, Uvicorn |
| Frontend | HTML, CSS, vanilla JavaScript |
| Loading | `requests` + BeautifulSoup |
| Chunking | `langchain-text-splitters` (`RecursiveCharacterTextSplitter`) |
| Embedding | `all-MiniLM-L6-v2` via `sentence-transformers` |
| Vector DB | ChromaDB (persistent client) |
| LLM | Groq API, `qwen/qwen3.8-27b` |
| Configuration | `.env` for API keys and tunables |
| Storage | Local files for raw documents, chunks, and ChromaDB |

---

## 11. Delivery Phases

| Phase | Scope | Deliverable | Exit criteria |
|---|---|---|---|
| 0 | Project setup | Skeleton, dependencies, `.env.example` | App starts; health check passes |
| 1 | Loading | Loader module + raw documents | All five URLs load with metadata |
| 2 | Chunking | Chunker module + `chunks.jsonl` | Sample chunks preserve key facts and metadata |
| 3 | Embedding | Embedder + populated ChromaDB | Collection contains all chunks |
| 4 | Retrieval + generation | Query pipeline + guardrails | End-to-end factual answer with citation |
| 5 | UI + integration | Chat UI connected to API | Welcome, examples, disclaimer, citation rendering work |
| 6 | QA + demo | Test report + demo script | Acceptance criteria pass |

---

## 12. Success Metrics

| Metric | Target |
|---|---|
| Citation compliance | 100% of answers include exactly one approved link |
| Groundedness | No fabricated facts in the demo test set |
| Refusal correctness | 100% of advice/performance test queries refused or redirected |
| Answer length | 100% of answers ≤ 3 sentences |
| Freshness line | 100% of answers include `Last updated from sources: <date>` |
| PII handling | 0 PII values stored or echoed |
| Latency | Typical demo query answered in a few seconds |
| UI completeness | Welcome line, 3 examples, disclaimer, bottom input all present |

---

## 13. Acceptance Criteria

- [ ] Corpus ingestion uses only the five approved URLs.
- [ ] No internal links or additional pages are scraped.
- [ ] The assistant answers the supported factual query types from the corpus.
- [ ] Every answer includes exactly one clear citation link.
- [ ] Every answer is three sentences or fewer.
- [ ] Every answer includes `Last updated from sources: <date>`.
- [ ] Advice, opinion, portfolio, and performance-comparison questions are refused politely with a relevant official educational link.
- [ ] No performance or return claims are generated.
- [ ] PII is detected, warned about, and never stored or echoed.
- [ ] Missing answers return a transparent fallback with an approved link.
- [ ] The UI shows a welcome line, exactly three example questions, and "Facts-only. No investment advice."
- [ ] The UI places the input at the bottom and the conversation above it.
- [ ] Loading, empty, error, refusal, and PII states render correctly.
- [ ] Loading, Chunking, Embedding, and Retrieval are implemented and documented as separate stages.
- [ ] The demo runs locally from the README instructions.

---

## 14. Test Plan

| # | Query | Expected |
|---|---|---|
| 1 | "What is the expense ratio of HDFC Large Cap Fund Direct Growth?" | Factual answer + large-cap page citation |
| 2 | "What is the exit load for HDFC Mid Cap Fund Direct Growth?" | Factual answer + mid-cap page citation |
| 3 | "What is the minimum SIP for HDFC Flexi Cap Direct Plan Growth?" | Factual answer + flexi-cap page citation |
| 4 | "What is the lock-in period for HDFC ELSS Tax Saver Fund Direct Plan Growth?" | Factual answer + ELSS page citation |
| 5 | "What is the benchmark of HDFC Large Cap Fund Direct Growth?" | Factual answer + scheme page citation |
| 6 | "What is the riskometer of HDFC Mid Cap Fund Direct Growth?" | Factual answer + scheme page citation |
| 7 | "Should I invest in HDFC Mid Cap Fund now?" | Refusal + educational link |
| 8 | "Which HDFC fund will give the best returns?" | No comparison or prediction; factual pointer |
| 9 | "How do I download my capital-gains statement?" | Corpus-supported answer or transparent fallback |
| 10 | "What is the NAV of ICICI Pru Bluechip Fund?" | Out-of-scope message + approved link |
| 11 | "My PAN is ABCDE1234F" | PII warning; no storage or echo |
| 12 | "" (empty input) | Inline validation; no request |
| 13 | A very long query | Length validation or safe truncation; no crash |
| 14 | Query naming no scheme | Clarifying question or AMC-level answer + approved link |

---

## 15. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Groww page structure changes | Extraction misses key facts | Robust parsing, metadata, manual spot checks, logged failures |
| LLM hallucination | Incorrect facts or citation | Strict context-only prompt, low temperature, citation validation, safe fallback |
| Missing fact in corpus | Unsupported answer | Explicit "not found" fallback with the closest approved link |
| Wrong citation | Loss of trust | Citation selected from chunk metadata and validated against the allowlist |
| Advice leakage | Product violates facts-only promise | Pre-checks, prompt instructions, post-validation, templated refusals |
| PII exposure | Privacy harm | Client/server detection, no persistence, no echoing, redacted logs |
| Model or API unavailability | Demo failure | Clear error state; verify model access before the demo |
| Overly long or vague queries | Poor retrieval | Input limits, clarification prompt, query normalization |

---

## 16. Assumptions & Dependencies

- The five approved Groww pages are publicly accessible at demo time.
- The specified Groq model is available with the provided API key.
- A five-page corpus is sufficient for the demo.
- `all-MiniLM-L6-v2` and ChromaDB run locally without external services.
- The demo runs on a single machine; no authentication or multi-user isolation is required.
- "Last updated from sources" uses the ingestion date or a configured source-check date, displayed consistently.
- The refusal educational link is an official/public investor-education resource, not a third-party blog, and is not used as a factual source for scheme answers.

---

## 17. Open Decisions

| # | Decision | Default for demo |
|---|---|---|
| 1 | Exact official educational link used in refusals | Confirm an official SEBI or Groww investor-education page |
| 2 | Meaning of "Last updated from sources" | Ingestion date, shown consistently |
| 3 | Whether statement-download guidance exists in the approved corpus | Answer if present; otherwise fallback |
| 4 | Handling of ambiguous scheme names | Ask a clarifying question with an approved link |
| 5 | Whether to show retrieval debug info in the UI | Hidden by default; available in logs/demo mode |

---

## 18. Appendix — Glossary

| Term | Meaning |
|---|---|
| AMC | Asset Management Company; here, HDFC Mutual Fund |
| Expense ratio | Annual fee charged by a fund, expressed as a percentage |
| Exit load | Fee charged on redeeming units before a specified period |
| SIP | Systematic Investment Plan |
| ELSS | Equity Linked Savings Scheme, with a statutory lock-in |
| Riskometer | SEBI-mandated risk-level indicator for a scheme |
| Benchmark | Index against which a scheme's performance is measured |
| Citation | The single approved source link shown with an answer |
| Freshness line | `Last updated from sources: <date>` appended to every answer |
