from crawler.local import ingest_dir
from crawler.store import Store
from tests.test_crawler import PAGE, make_pdf

SITE = "https://www.au.bank.in"


def test_local_ingest_resolves_urls_and_anchors(tmp_path):
    d = tmp_path / "local"; d.mkdir()
    (d / "a.html").write_text(f"<!-- saved from url=(0070){SITE}/personal-banking/savings-account/digital-savings-account.html -->" + PAGE.format(canon=""), encoding="utf-8")
    (d / "personal-banking__savings-account.html").write_text(PAGE.format(canon="").replace("Digital Savings", "General Savings").replace("Indian resident", "Indian national"), encoding="utf-8")
    (d / "sofc.pdf").write_bytes(make_pdf())
    (d / "x.html").write_text("<html><body><main><h1>Unknown</h1><p>nothing to see here</p></main></body></html>")
    (d / "bank.html").write_text('<html><head><link rel="canonical" href="https://www.bankbazaar.com/x"></head><body><p>third party page</p></body></html>')
    (d / "manifest.csv").write_text(f"file,url\nsofc.pdf,{SITE}/content/dam/aubank/schedule-of-charges.pdf\nx.html,{SITE}/x-page\n")
    (d / "sitemap.xml").write_text('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://www.au.bank.in/personal-banking/savings-account/digital-savings-account</loc><lastmod>2026-11-01T00:00:00Z</lastmod></url></urlset>')
    db = str(tmp_path / "t.db")
    s = ingest_dir(db, d, log=lambda *_: None)
    st = Store(db)
    urls = {r["url"] for r in st.db.execute("select url from pages where status='ok'")}
    assert f"{SITE}/personal-banking/savings-account/digital-savings-account" in urls   # saved-from comment, .html stripped
    assert f"{SITE}/personal-banking/savings-account" in urls                           # filename convention
    assert f"{SITE}/x-page" in urls                                                     # manifest
    assert st.bm25("cheque book")[0]["anchor_url"].endswith("schedule-of-charges.pdf#page=1")
    assert s["excluded"] == 1                                                           # bankbazaar rejected
    row = st.db.execute("select sitemap_lastmod from pages where url like '%digital-savings-account'").fetchone()
    assert row[0] == "2026-11-01T00:00:00Z"                                             # freshness taken from saved sitemap
