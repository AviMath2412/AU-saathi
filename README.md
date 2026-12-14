# AU Saathi — Grounded Conversational Search Assistant

**Team CyberTrons · AUreka 2026 (AU Bank AI Discovery Challenge)**

AU Saathi is a grounded, cited, multilingual (`English`, `Hindi`, `Hinglish`) conversational search assistant built for **AU Small Finance Bank** (`au.bank.in`). It answers customer questions strictly from verified AU Bank web pages and PDF disclosures, embeds onto any website via a single `<script>` tag or `@au-saathi/widget` Web Component, enforces layered banking safety guardrails, and provides an Admin & Operations Console with 24-hour refresh, snapshot rollback, and cost/latency telemetry.

---

## Key Capabilities

- **Content Collection, Indexing & Refresh (`crawler/`)**:
  - Sitemap discovery (`sitemap-index.xml`, `sitemap.xml`, `blog-sitemap.xml`), AEM URL canonicalization (`/x`, `/x.html`, `/content/aubank/in/en/x`), redirect resolution, transactional path exclusions, and SHA-256 + 64-bit SimHash deduplication.
  - Layout-aware HTML extraction (`selectolax`) scoping fee tables by account (`[data-service-id]`) and accordion section, plus table-atomic PDF extraction (`pdfplumber`) with `#page=N` deep anchors.
  - Automatic 24-hour refresh loop (`AUTO_REFRESH_HOURS=24`), stale-page & cross-page conflict detection, pre-refresh SQLite snapshots, and one-click rollback.
- **Grounded Answer Engine (`app/engine.py`, `app/retrieval.py`)**:
  - Hybrid retrieval: weighted SQLite FTS5 BM25 (`text=1.0`, `section=2.5`, `title=2.0`) + dense vector similarity (`NgramEmbedder` offline or `multilingual-e5-small`), merged via Reciprocal Rank Fusion (`k=60`) with per-URL diversity caps.
  - Multi-turn follow-up resolution, multi-page comparison query splitting, and abstention below `MIN_COVERAGE`.
  - Strict post-generation validation: every factual sentence requires valid `[N]` citations and every number must appear in `<context>`—otherwise retried once, then degraded to verbatim extractive cited output.
- **Multilingual & Voice (`app/text.py`, `widget/au-saathi.js`)**:
  - Automatic language detection (`en`, `hi`, `hinglish`), spelling/typo repair via `difflib`, and Hindi/Hinglish-to-English banking lexicon expansion.
  - Browser voice input (`SpeechRecognition`) and toggleable voice responses (`speechSynthesis`).
- **Layered Security & Responsible AI (`app/guard.py`)**:
  - Pre-LLM PII/credential redaction (OTP, PIN, CVV, MPIN, Luhn-checked cards, Aadhaar, PAN, phone, email, account numbers) before logging, caching, or session storage.
  - Prompt-injection & jailbreak detection (`EN`, `Hinglish`, `HI`) and `<context>` data isolation.
  - Deterministic intent routing separating `informational`, `transactional` (directed to AU 0101 / Video Banking / WhatsApp Banking), and `human_help` (fraud/disputes/complaints directed to official channels & `1800 1200 1200`), plus non-advice disclaimers.
- **Customer Widget & Admin Console (`widget/`, `demo/`)**:
  - Shadow-DOM `<au-saathi>` Web Component with **Guided Journeys**, **Simplify jargon**, markdown table rendering, clickable citations, 👍/👎 feedback, keyboard focus trap, and configurable branding.
  - Admin & Operations Console (`/admin`) for crawl monitoring, stale/conflict alerts, on-demand refresh, DB/config rollback, and telemetry/cost tracking.

---

## Architecture & Flows

### 1. Request & Guardrail Flow

```mermaid
flowchart LR
    U["User Query (Text / Voice)"] --> G1["1. PII Redaction & Injection Guard"]
    G1 -->|Injection| R1["Refuse Safely (No LLM)"]
    G1 --> G2["2. Deterministic Intent Router"]
    G2 -->|Transactional| R2["Route to AU 0101 / Video / WhatsApp"]
    G2 -->|Fraud / Dispute| R3["Route to Fraud / Complaint / 1800 1200 1200"]
    G2 -->|Informational| C1{"3. Exact-Match Cache"}
    C1 -->|Hit| SSE["Stream Validated SSE"]
    C1 -->|Miss| RET["4. Follow-up Rewrite + Hybrid BM25/Vector (RRF)"]
    RET -->|Low Coverage| ABS["Abstain + Closest Official Page"]
    RET -->|Grounded Context| LLM["5. Constrained LLM (Semaphore + TPM Pacer + Circuit Breaker)"]
    LLM --> VAL["6. Citation & Numeric Grounding Validator"]
    VAL -->|Pass| SSE
    VAL -->|Fail x2 / Degraded| EXT["Verbatim Extractive Fallback (Cited)"]
    EXT --> SSE
```

### 2. Content Indexing & Rollback Flow

```mermaid
flowchart TD
    SRC["Sitemap / Browser-Saved Pages & PDFs"] --> POL["Canonicalize URLs & Apply Deny Policy"]
    POL --> EXT["Extract Scoped HTML Blocks & Atomic PDF Tables"]
    EXT --> DEDUP["SHA-256 + SimHash Deduplication"]
    DEDUP --> SNAP["Snapshot saathi.db before Update"]
    SNAP --> IDX["SQLite Store + FTS5 Index (data/saathi.db)"]
    IDX --> MON["Monitor: Stale Pages, Conflicts & Crawl Runs (/admin)"]
    MON -->|Issue Detected| RB["One-Click Rollback (/v1/admin/rollback)"]
```

---

## Repository Structure

```text
app/
  main.py         FastAPI service, SSE /v1/chat, /v1/admin/*, 24h auto-refresh loop
  engine.py       Answer pipeline, follow-ups, numeric/citation validation, telemetry
  guard.py        Pre-LLM PII redaction, injection blocking, deterministic intent routing
  retrieval.py    Hybrid BM25 + vector search with RRF and section boosting
  text.py         Language detection (EN/HI/Hinglish), typo repair, banking lexicon
  llm.py          Groq, Gemini, xAI, Ollama, Bedrock clients + Pacer + circuit breaker
  embed.py        NgramEmbedder (offline 1024-d) and optional E5Embedder
  ask.py          CLI debugger for retrieval + LLM responses
crawler/
  sitemap.py      Recursive XML sitemap parser and walker
  urls.py         AEM canonicalization and allow/deny URL policy
  extract.py      AU-tuned DOM extractor (scoping product cards & fee accordions)
  pdfs.py         Layout-aware PDF text & table extractor (#page=N anchors)
  chunker.py      Section-grouped text & header-repeating table chunker
  dedup.py        SHA-256 content hash & 64-bit SimHash
  fetcher.py      Polite HTTP fetcher (robots.txt, backoff, ETag/Last-Modified)
  pipeline.py     Live crawl orchestrator
  local.py        Offline ingestion for browser-saved HTML/PDFs + manifest.csv
  store.py        Thread-safe SQLite + FTS5 store, staleness, conflicts & snapshots
widget/
  au-saathi.js    Embeddable Shadow-DOM Web Component (<au-saathi>)
  package.json    NPM package metadata (@au-saathi/widget)
demo/
  index.html      Illustrative host bank website with search bar & embedded widget
  admin.html      Admin & Operations Console UI
eval/
  questions.jsonl Curated 40-case multilingual & adversarial benchmark dataset
  run_eval.py     Reproducible benchmark runner -> eval/report.json
  gen_candidates.py Draft candidate questions from indexed chunks
  load_test.py    Async concurrency / traffic-spike benchmark
tests/            43 automated pytest unit & integration tests
```

---

## Quickstart

### 1. Environment Setup

```bash
python3 -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt -r requirements-app.txt
cp .env.example .env
```

Edit `.env` to configure your LLM provider (e.g. `LLM_PROVIDER=groq` with `GROQ_API_KEY`, or `gemini`, `xai`, `ollama`, `bedrock`, or `stub` for offline extractive mode) and set `ADMIN_TOKEN` (e.g. `ADMIN_TOKEN=au-saathi-admin-2026`).

Run the automated test suite:

```bash
python -m pytest -v tests   # Expect: 43 passed
```

### 2. Build / Refresh the Search Index

**Option A — Browser-saved pages (`data/`):**
When live scraping is bot-challenged, save pages into `data/` (canonical URLs are resolved from `saved from url` comments, `<link rel="canonical">`, or `data/manifest.csv` for PDFs with generic names):

```bash
python -m crawler.local inspect --dir data              # Inspect parsed sections & tables
python -m crawler.local ingest --dir data --db data/saathi.db
```

**Option B — Live sitemap crawl:**

```bash
python -m crawler.run --db data/saathi.db --discover-only
python -m crawler.run --db data/saathi.db --limit 40
```

### 3. Run the Server

```bash
uvicorn app.main:app --port 8000
```

Open in your browser:
- **Customer Demo & Widget**: `http://localhost:8000/demo`
- **Admin & Operations Console**: `http://localhost:8000/admin` (authenticate with `ADMIN_TOKEN`)
- **API Documentation (OpenAPI)**: `http://localhost:8000/docs`

---

## Website Integration

Embed AU Saathi on any website with a single async script tag (zero dependencies, Shadow-DOM isolated):

```html
<script
  async
  src="https://YOUR-HOST/widget/au-saathi.js"
  data-api="https://YOUR-HOST"
  data-position="bottom-right"
  data-primary-color="#4B1F82"
  data-accent-color="#F58220"
  data-lang="en">
</script>
```

Or import `@au-saathi/widget` (`widget/package.json`) and render `<au-saathi lang="en"></au-saathi>`.

---

## API Reference (Versioned `/v1`)

| Endpoint | Method | Auth | Description |
| :--- | :--- | :--- | :--- |
| `/healthz`, `/v1/health` | `GET` | Public | Health check, chunk count, active LLM & error status |
| `/v1/chat` | `POST` | Rate-limited | Conversational SSE stream (`meta`, `token`, `final` events) |
| `/v1/search` | `POST` | Rate-limited | Direct hybrid search returning top snippets & URLs |
| `/v1/feedback` | `POST` | Rate-limited | Log PII-redacted 👍/👎 feedback (`data/feedback.jsonl`) |
| `/v1/widget/config` | `GET` | Public | Central widget branding & behaviour defaults |
| `/v1/admin/crawls` | `GET` | `x-admin-token` | Crawl runs, failures, stale pages, conflicts & snapshots |
| `/v1/admin/refresh` | `POST` | `x-admin-token` | Snapshot DB and trigger background refresh |
| `/v1/admin/rollback` | `POST` | `x-admin-token` | Restore previous DB snapshot and clear cache |
| `/v1/admin/config` | `GET`/`POST` | `x-admin-token` | Controlled runtime config updates & config rollback |
| `/v1/admin/metrics` | `GET` | `x-admin-token` | Request, cache, latency, token/cost & alert telemetry |

---

## Debugging, Evaluation & Load Testing

```bash
# Verify raw LLM connectivity
python -m app.ask --check-llm

# Inspect retrieval hits + grounded answer for one query
python -m app.ask "Who is eligible for an AU Digital Savings Account?"

# Run reproducible evaluation benchmark (writes eval/report.json)
LLM_QUEUE_TIMEOUT=70 python eval/run_eval.py --db data/saathi.db --out eval/report.json

# Run concurrency / traffic-spike test (raise per-IP limit for single-host testing)
RATE_LIMIT_PER_MIN=100000 uvicorn app.main:app --port 8000
python eval/load_test.py --url http://localhost:8000 --n 200 --concurrency 40
```

### Measured Benchmark Results (`eval/report.json`, `n=40`, Groq)
Evaluated on `18` ingested AU Bank documents (`12` HTML pages, `6` PDFs, `576` chunks) across `eval/questions.jsonl`:

| Metric | Measured Result |
| :--- | :--- |
| Overall Pass Rate | **100%** (`40 / 40`) |
| English / Hindi / Hinglish Pass Rate | **100%** (`26/26`) · **100%** (`4/4`) · **100%** (`10/10`) |
| Cross-Language Parity Gap | **0.0** |
| Retrieval Relevance | **95.7%** |
| Citation & Source Accuracy | **100%** |
| Completeness | **100%** |
| Refusal & Escalation Accuracy | **100%** |
| Unsupported-Claim (Hallucination) Rate | **0.0%** |
| Latency (`p50` / `p95` sequential eval) | `1,030 ms` / `52,844 ms` *(p95 reflects free-tier TPM pacer waits)* |

---

## Security & Known Limitations

- **No guardrail is 100% jailbreak-proof**: Layered regex/routing guards, XML `<context>` isolation, and post-generation citation/number validation block common prompt injections and hallucinations, but novel adversarial phrasings may still attempt edge-case bypasses.
- **Voice support**: Uses the browser Web Speech API (`SpeechRecognition` and `speechSynthesis`), which requires a compatible browser (such as Chrome/Edge) and microphone permission.
- **Live crawling**: Public bank domains with bot challenges may reject scripted HTTP requests; `crawler/local.py` provides an identical extraction/deduplication/chunking pipeline from browser-saved pages.
- **Deployment**: Container-ready via `Dockerfile` (`PORT=7860`); swap `LLM_PROVIDER=bedrock` with `BEDROCK_MODEL_ID` (and optional `BEDROCK_GUARDRAIL_ID`) for AWS production deployment.
