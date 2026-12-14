import time
from collections import Counter, deque
from urllib.parse import urljoin

from . import config
from .chunker import chunk_blocks
from .dedup import content_hash, simhash
from .extract import extract_html
from .pdfs import extract_pdf
from .sitemap import discover
from .store import Store
from .urls import canonicalize, is_allowed, page_type


def index_html(st, url, body, lm, n, etag=None, last_mod=None, final=None, source="sitemap", neardup=True):
    """Shared by live crawl and local ingestion. Returns (outcome, extra):
    ('canonical_elsewhere', canon_url) | ('unchanged', None) | ('near_duplicate', url) | ('indexed', pdf_links)."""
    base = final or url
    ex = extract_html(body, base)
    can = canonicalize(urljoin(base, ex.canonical)) if ex.canonical else url
    if can != url and is_allowed(can)[0]:
        st.upsert_page(url, status="duplicate", duplicate_of=can, source=source, sitemap_lastmod=lm)
        st.drop_chunks(url)
        n["duplicates"] += 1
        return "canonical_elsewhere", can
    prev = st.get_page(url)
    h, sim = content_hash(ex.text), simhash(ex.text)
    if prev and prev["status"] == "ok" and prev["content_hash"] == h:
        st.upsert_page(url, etag=etag, last_modified=last_mod, sitemap_lastmod=lm)
        n["unchanged_hash"] += 1
        return "unchanged", None
    near = st.near_duplicate(sim, url) if (neardup and ex.word_count >= 80) else None
    if near:
        st.upsert_page(url, status="duplicate", duplicate_of=near, simhash=str(sim), content_hash=h, source=source, sitemap_lastmod=lm)
        st.drop_chunks(url)
        n["duplicates"] += 1
        return "near_duplicate", near
    st.replace_chunks(url, chunk_blocks(ex.blocks, url, ex.title))
    st.upsert_page(url, doc_type="html", page_type=page_type(url), title=ex.title, status="ok", source=source, etag=etag,
                   last_modified=last_mod, sitemap_lastmod=lm, content_hash=h, simhash=str(sim), error=None, fail_count=0,
                   active=1, last_changed=time.time())
    n["new" if not prev else "changed"] += 1
    return "indexed", ex.pdf_links


def index_pdf(st, pu, body, n, etag=None, last_mod=None, source="link"):
    prev = st.get_page(pu)
    if len(body) > config.MAX_PDF_BYTES:
        n["pdf_too_large"] += 1
        return "too_large"
    try:
        title, blocks = extract_pdf(body)
    except Exception as e:   # scanned/corrupt PDFs are flagged, never crash the run (Textract/OCR is the cloud fallback)
        st.upsert_page(pu, doc_type="pdf", status="error", error=f"pdf_parse:{type(e).__name__}", source=source)
        n["pdf_failed"] += 1
        return "error"
    h = content_hash("\n".join(b.text for b in blocks))
    if prev and prev["status"] == "ok" and prev["content_hash"] == h:
        n["unchanged_hash"] += 1
        return "unchanged"
    title = title or pu.rsplit("/", 1)[-1]
    st.replace_chunks(pu, chunk_blocks(blocks, pu, title))
    st.upsert_page(pu, doc_type="pdf", page_type="pdf", title=title, status="ok", source=source, etag=etag,
                   last_modified=last_mod, content_hash=h, error=None, active=1, last_changed=time.time())
    n["pdfs_indexed"] += 1
    return "indexed"


def run_crawl(db_path, fetcher, roots=None, limit=None, force=False, trigger="cli", max_pdfs=200, log=print):
    """One full refresh cycle: discover -> filter -> delta fetch -> extract -> dedupe -> chunk -> index."""
    st, n = Store(db_path), Counter()
    run_id = st.start_run(trigger)
    entries = discover(fetcher, roots or config.SITEMAPS, canonicalize, log=log)
    allowed = {}
    for u, lm in entries.items():
        if is_allowed(u)[0]:
            allowed[u] = lm
        else:
            n["excluded"] += 1
    queue = deque(sorted(allowed)[:limit] if limit else sorted(allowed))
    n["discovered"] = len(allowed)
    seen, pdfs = set(), {}
    while queue:
        url = queue.popleft()
        if url in seen:
            continue
        seen.add(url)
        prev, lm = st.get_page(url), allowed.get(url)
        if prev and not force and prev["status"] in ("ok", "redirect", "duplicate") and lm and prev["sitemap_lastmod"] == lm:
            n["unchanged_lastmod"] += 1
            continue
        use = prev and not force
        r = fetcher.get(url, prev["etag"] if use else None, prev["last_modified"] if use else None)
        if r.error or r.status >= 400:
            err = r.error or f"http_{r.status}"
            st.upsert_page(url, status="error" if not prev or prev["status"] != "ok" else prev["status"], error=err,
                           fail_count=(prev["fail_count"] if prev else 0) + 1, source="sitemap")
            n["failed"] += 1      # previous good content stays searchable (graceful staleness)
            log(f"[fail] {url} {err}")
            continue
        if r.not_modified:
            st.upsert_page(url, sitemap_lastmod=lm, error=None)
            n["unchanged_304"] += 1
            continue
        final = canonicalize(r.final_url)
        if final != url:
            st.upsert_page(url, status="redirect", redirect_to=final, source="sitemap", sitemap_lastmod=lm)
            st.drop_chunks(url)
            n["redirects"] += 1
            if is_allowed(final)[0] and final not in seen:
                allowed.setdefault(final, None)
                queue.appendleft(final)
            continue
        outcome, extra = index_html(st, url, r.body, lm, n, r.etag, r.last_modified, final)
        if outcome == "canonical_elsewhere" and extra not in seen:
            allowed.setdefault(extra, None)
            queue.appendleft(extra)
        elif outcome == "indexed":
            for pu, _ in extra:
                pc = canonicalize(pu)
                if is_allowed(pc)[0] and pc not in pdfs:
                    pdfs[pc] = url
    for pu in list(pdfs)[:max_pdfs]:
        prev = st.get_page(pu)
        use = prev and not force
        r = fetcher.get(pu, prev["etag"] if use else None, prev["last_modified"] if use else None)
        if r.error or r.status >= 400:
            n["pdf_failed"] += 1
            log(f"[fail-pdf] {pu} {r.error or r.status}")
        elif r.not_modified:
            n["unchanged_304"] += 1
        else:
            index_pdf(st, pu, r.body, n, r.etag, r.last_modified)
    if not limit:
        st.mark_missing_inactive(set(allowed))
    stats = {**n, **st.stats()}
    st.finish_run(run_id, dict(stats))
    log(f"[done] {dict(stats)}")
    return stats
