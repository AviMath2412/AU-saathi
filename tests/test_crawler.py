import io
import httpx
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, Paragraph
from reportlab.lib.styles import getSampleStyleSheet

from crawler.chunker import chunk_blocks
from crawler.dedup import hamming, simhash
from crawler.extract import extract_html
from crawler.fetcher import Fetcher
from crawler.pdfs import extract_pdf
from crawler.pipeline import run_crawl
from crawler.sitemap import parse_sitemap
from crawler.store import Store
from crawler.urls import canonicalize, is_allowed

SITE = "https://www.au.bank.in"


def make_pdf():
    buf = io.BytesIO()
    st = getSampleStyleSheet()
    rows = [["Service", "Charge"], ["Cheque book", "As per schedule"], ["Duplicate statement", "As per schedule"]]
    t = Table(rows, style=[("GRID", (0, 0), (-1, -1), 0.5, "black")])
    SimpleDocTemplate(buf, pagesize=A4).build([Paragraph("Schedule of Charges", st["Title"]),
                                               Paragraph("Charges apply as listed below.", st["Normal"]), t])
    return buf.getvalue()


PAGE = """<html lang="en"><head><title>Digital Savings Account | AU</title>
<link rel="canonical" href="{canon}"></head><body><nav>menu menu</nav><main>
<h1>AU Digital Savings Account</h1><p>Try saying something</p>
<h2>Eligibility</h2><p>Applicant must be an Indian resident above 18 years with valid KYC documents.</p>
<h2>Documents</h2><ul><li>Aadhaar Card</li><li>PAN Card</li></ul>
<h2>FAQs</h2><button aria-expanded="false">How do I open this account?</button><p>Use Video Banking.</p>
<table><tr><th>Slab</th><th>Rate</th></tr><tr><td>Up to 1 lakh</td><td>as published</td></tr></table>
<a href="/content/dam/aubank/schedule-of-charges.pdf">Schedule of Charges</a>
</main><footer>footer</footer></body></html>"""


class FakeSite:
    def __init__(self):
        self.hits = []
        self.pdf = make_pdf()
        self.etag = '"v1"'

    def __call__(self, req: httpx.Request):
        p = req.url.path
        self.hits.append((p, req.headers.get("if-none-match")))
        if p == "/robots.txt":
            return httpx.Response(200, text="User-agent: Python-urllib\nDisallow: /\nUser-agent: *\nDisallow: /sample-homepage")
        if p == "/sitemap-index.xml":
            return httpx.Response(200, text=f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>{SITE}/sitemap.xml</loc></sitemap></sitemapindex>')
        if p == "/sitemap.xml":
            urls = ["/personal-banking/savings-account/digital-savings-account", "/personal-banking/savings-account/digital-savings-account.html",
                    "/content/aubank/in/en/personal-banking/savings-account/digital-savings-account", "/apply-now", "/netbanking/login",
                    "/old-page", "/sample-homepage"]
            body = "".join(f"<url><loc>{SITE}{u}</loc><lastmod>2026-11-01T00:00:00Z</lastmod></url>" for u in urls)
            return httpx.Response(200, text=f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>')
        if p == "/personal-banking/savings-account/digital-savings-account":
            if req.headers.get("if-none-match") == self.etag:
                return httpx.Response(304)
            return httpx.Response(200, text=PAGE.format(canon=f"{SITE}{p}"), headers={"etag": self.etag, "content-type": "text/html"})
        if p == "/old-page":
            return httpx.Response(301, headers={"location": f"{SITE}/personal-banking/savings-account/digital-savings-account"})
        if p.endswith(".pdf"):
            return httpx.Response(200, content=self.pdf, headers={"content-type": "application/pdf"})
        return httpx.Response(404)


@pytest.fixture
def env(tmp_path):
    site = FakeSite()
    client = httpx.Client(transport=httpx.MockTransport(site), follow_redirects=True)
    f = Fetcher(client=client, delay=0, retries=1)
    f._sleep = lambda s: None
    return site, f, str(tmp_path / "t.db")


def test_canonicalize_collapses_aem_variants():
    base = f"{SITE}/personal-banking/savings-account"
    for v in (base, base + ".html", base + "/", base + "?hl=en-US", f"{SITE}/content/aubank/in/en/personal-banking/savings-account"):
        assert canonicalize(v) == base


def test_policy_excludes_transactional():
    assert not is_allowed(f"{SITE}/apply-now")[0]
    assert not is_allowed(f"{SITE}/netbanking/login")[0]
    assert not is_allowed("https://www.bankbazaar.com/x")[0]
    assert is_allowed(f"{SITE}/service-fee")[0]


def test_sitemap_index_and_urlset():
    k, items = parse_sitemap(b'<sitemapindex xmlns="x"><sitemap><loc>a</loc><lastmod>1</lastmod></sitemap></sitemapindex>')
    assert k == "index" and items == [("a", "1")]


def test_extract_html_strips_noise_keeps_tables_and_faq():
    ex = extract_html(PAGE.format(canon="").encode(), SITE + "/x")
    texts = [b.text for b in ex.blocks]
    assert ex.title == "AU Digital Savings Account"
    assert not any("menu" in t or "Try saying" in t or t == "footer" for t in texts)
    assert any(b.kind == "table" and "| Slab | Rate |" in b.text for b in ex.blocks)
    assert "How do I open this account?" in texts
    assert ex.pdf_links[0][0].endswith("schedule-of-charges.pdf")


def test_pdf_tables_are_atomic_with_page_anchor():
    title, blocks = extract_pdf(make_pdf())
    tables = [b for b in blocks if b.kind == "table"]
    assert tables and "Cheque book" in tables[0].text and tables[0].page == 1
    assert not any("Cheque book" in b.text for b in blocks if b.kind == "text")   # no duplicate table text
    ch = chunk_blocks(blocks, "https://x/doc.pdf", title)
    assert any(c.anchor_url == "https://x/doc.pdf#page=1" and c.kind == "table" for c in ch)


def test_long_table_split_repeats_header():
    from crawler.models import Block
    md = "| a | b |\n|---|---|\n" + "\n".join(f"| r{i} | " + "w " * 30 + "|" for i in range(40))
    ch = chunk_blocks([Block("table", md, "S")], "u", "t", max_words=100)
    assert len(ch) > 1 and all(c.text.startswith("| a | b |") for c in ch)


def test_simhash_near_duplicates():
    a = "the quick brown fox jumps over the lazy dog " * 20
    assert hamming(simhash(a), simhash(a + " extra")) <= 3
    assert hamming(simhash(a), simhash("completely different banking text about fixed deposits " * 20)) > 10


def test_full_crawl_dedupes_redirects_excludes_and_deltas(env):
    site, f, db = env
    s = run_crawl(db, f, log=lambda *_: None)
    assert s["excluded"] == 3 and s["discovered"] == 2        # /apply-now, /netbanking/login, /sample-homepage dropped
    assert s["pages_ok"] == 1                                    # 3 URL variants collapse into 1 canonical page
    assert s["pdfs_indexed"] == 1 and s["redirects"] == 1
    st = Store(db)
    hit = st.bm25("cheque book charges")[0]
    assert hit["anchor_url"].endswith("schedule-of-charges.pdf#page=1")
    # Run 2: sitemap lastmod unchanged -> no page fetches at all
    site.hits.clear()
    s2 = run_crawl(db, f, log=lambda *_: None)
    assert s2["unchanged_lastmod"] >= 1
    assert not any(p.endswith("digital-savings-account") for p, _ in site.hits)
    # Run 3: forced but server returns 304 via ETag
    s3 = run_crawl(db, f, force=True, log=lambda *_: None)
    assert s3["pages_ok"] == 1


def test_failure_keeps_stale_content_and_records_error(env):
    site, f, db = env
    run_crawl(db, f, log=lambda *_: None)
    f.client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503) if "digital" in r.url.path else site(r)), follow_redirects=True)
    f._robots.clear()
    s = run_crawl(db, f, force=True, log=lambda *_: None)
    assert s["failed"] >= 1
    st = Store(db)
    assert st.bm25("Aadhaar")      # old content still searchable
    assert st.stale_pages(max_age_hours=24)  # failed page surfaced as stale
