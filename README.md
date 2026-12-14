# AU Saathi (Team CyberTrons, AUreka 2026)
Grounded, cited, multilingual discovery assistant for au.bank.in. Free-tier stack. 29 automated tests.

## 0. Setup (5 min)
    python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt -r requirements-app.txt
    python -m pytest -q tests                                # expect: 29 passed
    cp .env.example .env                                     # then add ONE free key (Gemini or Groq); or leave LLM_PROVIDER=stub

## 1. Build the index from pages saved in YOUR browser (the site challenges scripts, so we do not script it)
Your saved pages can stay in `data/` (the `*_files` asset folders are ignored automatically). The URL of each page is read from its
`<link rel=canonical>` / Chrome's "saved from url" comment, so file names do not matter. PDFs need a `manifest.csv` row (file,url).
    python -m crawler.local inspect --dir data                 # FIRST: shows how each page parses; paste the output back if anything looks off
    python -m crawler.local ingest --dir data --db data/saathi.db
    python -m crawler.local find data/sitemap.xml savings      # optional: exact URLs from a saved sitemap
The ingest report lists files with unknown URL and the PDFs your pages link to that you still need to download.

## 2. Run
    # .env is loaded automatically (real environment variables override it)
    uvicorn app.main:app --port 8000
    open http://localhost:8000/demo           # widget + search bar on an illustrative host page
    open http://localhost:8000/admin          # operational dashboard, crawl status, rollback & config
Admin APIs: `/v1/admin/crawls`, `/v1/admin/refresh` (with pre-refresh DB snapshot), `/v1/admin/rollback`, `/v1/admin/config`, `/v1/admin/metrics` (require `x-admin-token: $ADMIN_TOKEN`). OpenAPI docs at `/docs`.

## Re-ingest after upgrading (extraction changed)
    rm data/saathi.db && python -m crawler.local ingest --dir data --db data/saathi.db

## 2b. Debug (use this before guessing)
    python -m app.ask --check-llm                 # one raw provider call: prints the real HTTP status/body if the LLM is failing
    python -m app.ask "who is eligible for a digital savings account?"      # retrieval hits + answer + any LLM error
    LLM_QUEUE_TIMEOUT=70 python eval/run_eval.py --db data/saathi.db         # waits for the free-tier token budget instead of degrading
Free-tier limits are per minute in TOKENS as well as requests. The pacer (LLM_TPM, default 9000) spaces calls so the eval does not trigger 429s.

## 3. Measure
    python eval/gen_candidates.py --db data/saathi.db --n 80      # drafts questions from YOUR pages (review them!)
    python eval/run_eval.py --db data/saathi.db      # writes eval/report.json (only MEASURED numbers)

## 4. Spike test (judges will do this)
    RATE_LIMIT_PER_MIN=100000 uvicorn app.main:app --port 8000      # one machine = one IP, so lift the per-IP limit for the test
    python eval/load_test.py --url http://localhost:8000 --n 200 --concurrency 40
Under load the LLM is capped (LLM_CONCURRENCY, default 4); callers that would wait longer than LLM_QUEUE_TIMEOUT (6 s) get the extractive,
still-cited answer instead of a timeout, and repeat questions are served from an answer cache.

## Design notes & known limitations
Guard (PII redaction, injection, routing) -> follow-up rewrite -> BM25 + vector search -> RRF -> constrained LLM -> validation
(citations must exist, every number must appear in the retrieved text, else retry then extractive fallback) -> only validated text is streamed.
LLM down or rate-limited -> circuit breaker -> extractive answers straight from the cited chunks (still grounded).
Known limitations: no guardrail is 100% jailbreak-proof against novel adversarial phrasing; voice input/output relies on browser Web Speech API support; live web crawling requires non-challenged network access (local browser-saved ingestion is used when bot protection blocks direct fetches).
