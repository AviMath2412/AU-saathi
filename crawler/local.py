"""Offline ingestion of files saved from a browser (used when the site serves a bot challenge to scripts).
Same extract -> dedupe -> chunk -> Store pipeline as the live crawler.

URL resolution order for each file:  manifest.csv (file,url)  >  '<!-- saved from url=(NN)URL -->' comment (Chrome)
  >  <link rel=canonical> / og:url  >  filename convention  personal-banking__savings-account__x.html

    python -m crawler.local ingest --dir data/local --db data/saathi.db
    python -m crawler.local find data/local/sitemap.xml savings     # list sitemap URLs matching a keyword
"""
import argparse
import csv
import re
from urllib.parse import unquote, urljoin
from collections import Counter
from pathlib import Path

from selectolax.lexbor import LexborHTMLParser

from .pipeline import index_html, index_pdf
from .sitemap import parse_sitemap
from .store import Store
from .urls import canonicalize, is_allowed

SAVED_FROM = re.compile(r"<!--\s*saved from url=\(\d+\)\s*(\S+?)\s*-->", re.I)
SITE = "https://www.au.bank.in"


def _manifest(d: Path):
    m = {}
    f = d / "manifest.csv"
    if f.exists():
        for row in csv.DictReader(f.open(encoding="utf-8-sig")):
            if row.get("file") and row.get("url"):
                m[row["file"].strip()] = row["url"].strip()
    return m


def resolve_url(path: Path, body: bytes, manifest: dict):
    html = path.suffix.lower() in (".html", ".htm")
    if path.name in manifest and not html:
        return manifest[path.name]
    if html:
        head = body[:4000].decode("utf-8", errors="replace")
        m = SAVED_FROM.search(head)
        if m and m.group(1).startswith("http"):
            return m.group(1)
        t = LexborHTMLParser(body.decode("utf-8", errors="replace"))
        for sel, attr in (("link[rel=canonical]", "href"), ("meta[property='og:url']", "content")):
            n = t.css_first(sel)
            if n and (n.attributes.get(attr) or "").startswith("http"):
                return n.attributes[attr]
    if path.name in manifest:        # for HTML the URL embedded in the page wins; the manifest is the fallback
        return manifest[path.name]
    if "__" in path.stem:
        return f"{SITE}/" + path.stem.replace("__", "/") + (".pdf" if path.suffix.lower() == ".pdf" else "")
    return None


def _pdf_name_map(files):
    """basename (url-decoded, lower) -> canonical PDF URL, read from the links inside your saved pages.
    So a PDF you click-download as 'AU Current Account Value_20214-new.pdf' is matched to its real URL automatically."""
    m = {}
    for p in files:
        if p.suffix.lower() in (".html", ".htm"):
            for href in re.findall(r"""href=["']([^"']+?\.pdf[^"']*)["']""", p.read_bytes().decode("utf-8", errors="replace"), re.I):
                u = canonicalize(urljoin(SITE + "/", href.split("?")[0].split("#")[0]))
                m.setdefault(unquote(u.rsplit("/", 1)[-1]).lower(), set()).add(u)
    return m


def ingest_dir(db_path, d, log=print):
    d = Path(d)
    st, n = Store(db_path), Counter()
    run_id = st.start_run("local")
    manifest = _manifest(d)
    lastmods = {}
    for x in sorted(d.rglob("*.xml")):
        if any(part.endswith("_files") for part in x.parts):
            continue
        try:
            kind, items = parse_sitemap(x.read_bytes())
            if kind == "urlset":
                lastmods.update({canonicalize(u): lm for u, lm in items})
        except Exception:
            log(f"[warn] could not parse sitemap file {x.name}")
    unresolved, pdf_refs, have_pdf = [], {}, set()
    pdf_names = None
    files = [p for p in sorted(d.rglob("*")) if p.is_file() and not any(part.endswith("_files") for part in p.parts)
             and p.suffix.lower() in (".html", ".htm", ".pdf")]
    for p in files:
        body = p.read_bytes()
        raw = resolve_url(p, body, manifest)
        if not raw and p.suffix.lower() == ".pdf":
            pdf_names = pdf_names if pdf_names is not None else _pdf_name_map(files)
            base = re.sub(r"\s\(\d+\)(?=\.pdf$)", "", p.name).lower()      # browsers add ' (1)' to repeated downloads
            cands = pdf_names.get(base, set())
            raw = next(iter(cands)) if len(cands) == 1 else None
            if len(cands) > 1:                      # e.g. several different files are all called English.pdf
                log(f"[ambiguous] {p.name} matches {len(cands)} URLs; add it to manifest.csv:")
                for u in sorted(cands):
                    log(f"     {p.name},{u}")
        if not raw:
            unresolved.append(p.name)
            continue
        url = canonicalize(raw)
        ok, why = is_allowed(url)
        if not ok:
            log(f"[skip] {p.name}: {why} ({url})")
            n["excluded"] += 1
            continue
        if p.suffix.lower() == ".pdf":
            index_pdf(st, url, body, n, source="local")
            have_pdf.add(url)
            continue
        outcome, extra = index_html(st, url, body, lastmods.get(url), n, source="local")
        log(f"[{outcome}] {url}")
        if outcome == "indexed":
            for pu, txt in extra:
                pdf_refs.setdefault(canonicalize(pu), txt)
    missing = {u: t for u, t in pdf_refs.items() if u not in have_pdf}
    stats = {**n, **st.stats()}
    st.finish_run(run_id, dict(stats))
    log(f"[done] {dict(stats)}")
    if unresolved:
        log("\nFiles with unknown URL. Add them to manifest.csv (columns: file,url) or rename like  a__b__c.html :")
        for u in unresolved:
            log(f"    {u}")
    if missing:
        pri = lambda u: (0 if re.search(r"service-fee|soc|mitc|charges|casa", u, re.I) else 1, u)
        ordered = sorted(missing, key=pri)
        (d / "missing_pdfs.txt").write_text("\n".join(f"{u}\t{missing[u]}" for u in ordered), encoding="utf-8")
        log(f"\n{len(missing)} PDFs are linked from your saved pages but not saved. Full list: {d / 'missing_pdfs.txt'}")
        log("Open these in your browser and save them with the default file name (they are matched to their URL automatically):")
        for u in ordered[:8]:
            log(f"    {u}   [{missing[u]}]")
    return {**stats, "unresolved": unresolved, "missing_pdfs": list(missing)}


def inspect_dir(d, n_blocks=5, only=None, width=110, skip=0, log=print):
    """Shows how each saved page parses. Paste this output back to tune extraction on the real markup."""
    from collections import Counter
    from .extract import extract_html
    d, manifest, common = Path(d), _manifest(Path(d)), Counter()
    for p in sorted(d.rglob("*.htm*")):
        if any(part.endswith("_files") for part in p.parts) or (only and only.lower() not in p.name.lower()):
            continue
        body = p.read_bytes()
        url = resolve_url(p, body, manifest)
        ex = extract_html(body, url or SITE)
        log(f"\n== {p.name}\n   url={canonicalize(url) if url else 'UNKNOWN'}  title={ex.title!r}  blocks={len(ex.blocks)} words={ex.word_count} "
            f"tables={sum(b.kind == 'table' for b in ex.blocks)} pdf_links={len(ex.pdf_links)}")
        secs = list(dict.fromkeys(b.section for b in ex.blocks))[:8]
        log(f"   sections: {secs}")
        for b in ex.blocks[skip:skip + n_blocks]:
            log(f"   [{b.kind}] sec={b.section[-60:]!r} :: {b.text[:width]!r}")
        common.update({b.text for b in ex.blocks})
    rep = [(t, c) for t, c in common.items() if c >= 3]
    if rep:
        log("\nBoilerplate suspects (same text on 3+ pages):")
        for t, c in sorted(rep, key=lambda x: -x[1])[:15]:
            log(f"   {c}x {t[:100]!r}")


def find(sitemap_file, keyword):
    kind, items = parse_sitemap(Path(sitemap_file).read_bytes())
    hits = [(canonicalize(u), lm) for u, lm in items if keyword.lower() in u.lower() and is_allowed(canonicalize(u))[0]]
    for u, lm in sorted(set(hits)):
        print(f"{u}   {lm or ''}")
    print(f"-- {len(hits)} match(es) of {len(items)}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ingest"); a.add_argument("--dir", default="data/local"); a.add_argument("--db", default="data/saathi.db")
    i = sub.add_parser("inspect"); i.add_argument("--dir", default="data"); i.add_argument("--only"); i.add_argument("--blocks", type=int, default=5); i.add_argument("--width", type=int, default=110); i.add_argument("--skip", type=int, default=0)
    f = sub.add_parser("find"); f.add_argument("sitemap"); f.add_argument("keyword")
    x = ap.parse_args()
    if x.cmd == "ingest":
        ingest_dir(x.db, x.dir)
    elif x.cmd == "inspect":
        inspect_dir(x.dir, x.blocks, x.only, x.width, x.skip)
    else:
        find(x.sitemap, x.keyword)


if __name__ == "__main__":
    main()
