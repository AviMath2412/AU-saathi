import json
import re
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages(
  url TEXT PRIMARY KEY, doc_type TEXT, page_type TEXT, title TEXT, status TEXT, source TEXT,
  etag TEXT, last_modified TEXT, sitemap_lastmod TEXT, content_hash TEXT, simhash TEXT,
  duplicate_of TEXT, redirect_to TEXT, error TEXT, fail_count INTEGER DEFAULT 0, active INTEGER DEFAULT 1,
  first_seen REAL, last_crawled REAL, last_changed REAL);
CREATE TABLE IF NOT EXISTS chunks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, anchor_url TEXT, title TEXT, section TEXT,
  kind TEXT, page INTEGER, text TEXT, embed_text TEXT);
CREATE INDEX IF NOT EXISTS chunks_url ON chunks(url);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, section, title, tokenize='porter unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS crawl_runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, trigger TEXT, started REAL, finished REAL, stats TEXT);
"""


class Store:
    def __init__(self, path):
        self._lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def get_page(self, url):
        with self._lock:
            return self.db.execute("SELECT * FROM pages WHERE url=?", (url,)).fetchone()

    def upsert_page(self, url, **f):
        now = time.time()
        with self._lock:
            if self.get_page(url) is None:
                self.db.execute("INSERT INTO pages(url, first_seen) VALUES(?,?)", (url, now))
            f.setdefault("last_crawled", now)
            cols = ", ".join(f"{k}=?" for k in f)
            self.db.execute(f"UPDATE pages SET {cols} WHERE url=?", (*f.values(), url))
            self.db.commit()

    def drop_chunks(self, url):
        with self._lock:
            ids = [r[0] for r in self.db.execute("SELECT id FROM chunks WHERE url=?", (url,))]
            for i in ids:
                self.db.execute("DELETE FROM chunks_fts WHERE rowid=?", (i,))
            self.db.execute("DELETE FROM chunks WHERE url=?", (url,))

    def replace_chunks(self, url, chunks):
        with self._lock:
            self.drop_chunks(url)
            for c in chunks:
                cur = self.db.execute(
                    "INSERT INTO chunks(url,anchor_url,title,section,kind,page,text,embed_text) VALUES(?,?,?,?,?,?,?,?)",
                    (c.url, c.anchor_url, c.title, c.section, c.kind, c.page, c.text, c.embed_text))
                self.db.execute("INSERT INTO chunks_fts(rowid,text,section,title) VALUES(?,?,?,?)",
                                (cur.lastrowid, c.text, c.section, c.title))
            self.db.commit()

    def near_duplicate(self, sim: int, exclude: str, k=3):
        with self._lock:
            for r in self.db.execute("SELECT url, simhash FROM pages WHERE status='ok' AND simhash IS NOT NULL AND url<>?", (exclude,)):
                if bin(int(r["simhash"]) ^ sim).count("1") <= k:
                    return r["url"]
            return None

    def mark_missing_inactive(self, seen):
        with self._lock:
            for r in self.db.execute("SELECT url FROM pages WHERE source='sitemap' AND active=1").fetchall():
                if r["url"] not in seen:
                    self.db.execute("UPDATE pages SET active=0 WHERE url=?", (r["url"],))
                    self.drop_chunks(r["url"])
            self.db.commit()

    def start_run(self, trigger):
        with self._lock:
            cur = self.db.execute("INSERT INTO crawl_runs(trigger,started) VALUES(?,?)", (trigger, time.time()))
            self.db.commit()
            return cur.lastrowid

    def finish_run(self, run_id, stats):
        with self._lock:
            self.db.execute("UPDATE crawl_runs SET finished=?, stats=? WHERE id=?", (time.time(), json.dumps(stats), run_id))
            self.db.commit()

    def bm25(self, query, k=5):
        toks = re.findall(r"\w+", query, re.U)
        if not toks:
            return []
        q = " OR ".join(f'"{t}"' for t in toks)
        with self._lock:
            return self.db.execute(
                "SELECT c.anchor_url, c.section, c.kind, substr(c.text,1,160) AS snippet FROM chunks_fts f "
                "JOIN chunks c ON c.id=f.rowid WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts) LIMIT ?", (q, k)).fetchall()

    def stats(self):
        with self._lock:
            q = lambda s: self.db.execute(s).fetchone()[0]
            return {"pages_ok": q("SELECT COUNT(*) FROM pages WHERE status='ok' AND doc_type='html'"),
                    "duplicates": q("SELECT COUNT(*) FROM pages WHERE status='duplicate'"),
                    "failed": q("SELECT COUNT(*) FROM pages WHERE status='error'"),
                    "pdfs": q("SELECT COUNT(*) FROM pages WHERE doc_type='pdf' AND status='ok'"),
                    "chunks": q("SELECT COUNT(*) FROM chunks")}

    def bm25_ids(self, query_terms, k=20):
        """query_terms: list of already-normalised tokens. Returns [(chunk_id, score)] best first (score>0 = better)."""
        toks = [t for t in query_terms if t]
        if not toks:
            return []
        q = " OR ".join(f'"{t}"' for t in toks)
        with self._lock:
            rows = self.db.execute(
                "SELECT rowid, bm25(chunks_fts, 1.0, 2.5, 2.0) AS s FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY s LIMIT ?",
                (q, k),
            ).fetchall()
        return [(r["rowid"], -r["s"]) for r in rows]

    def all_chunks(self):
        with self._lock:
            return self.db.execute("SELECT c.* FROM chunks c JOIN pages p ON p.url=c.url WHERE p.status='ok' AND p.active=1").fetchall()

    def stale_pages(self, max_age_hours=24.0):
        """Return active pages that have failed or have not been refreshed within max_age_hours."""
        cutoff = time.time() - max_age_hours * 3600
        with self._lock:
            rows = self.db.execute(
                "SELECT url, doc_type, status, fail_count, error, last_crawled, last_changed "
                "FROM pages WHERE active=1 AND (status='error' OR fail_count > 0 OR last_crawled IS NULL OR last_crawled < ?) "
                "ORDER BY COALESCE(last_crawled, 0) ASC LIMIT 100",
                (cutoff,),
            ).fetchall()
        now = time.time()
        out = []
        for r in rows:
            d = dict(r)
            d["age_hours"] = round((now - r["last_crawled"]) / 3600, 1) if r["last_crawled"] else None
            out.append(d)
        return out

    def detect_conflicts(self):
        """Detect potential outdated or conflicting content across active pages (e.g. differing effective dates or rates)."""
        wef_rx = re.compile(r"(?:w\.e\.f\.?|applicable from|effective from)\s*([0-9]{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+,?\s*20\d{2}|20\d{2})", re.I)
        amb_rx = re.compile(r"(?:minimum\s+average\s+monthly\s+balance|amb)\D{0,40}(?:inr|rs\.?|₹)\s*([\d,]+)", re.I)
        by_topic = {}
        with self._lock:
            rows = self.db.execute(
                "SELECT c.url, c.title, c.section, c.text, p.last_crawled FROM chunks c JOIN pages p ON p.url=c.url WHERE p.status='ok' AND p.active=1"
            ).fetchall()
        for r in rows:
            dates = set(wef_rx.findall(r["text"]))
            if dates:
                key = ("effective_date", r["title"] or r["url"])
                by_topic.setdefault(key, []).append({"url": r["url"], "values": sorted(dates), "section": r["section"]})
            amts = set(amb_rx.findall(r["text"]))
            if amts and "value" in (r["section"] + " " + r["url"]).lower():
                key = ("amb_value_savings", "AU Value Savings Account AMB")
                by_topic.setdefault(key, []).append({"url": r["url"], "values": sorted(amts), "section": r["section"]})
        conflicts = []
        for (kind, subject), items in by_topic.items():
            urls = {i["url"] for i in items}
            vals = {v for i in items for v in i["values"]}
            if len(urls) > 1 and len(vals) > 1:
                conflicts.append({"kind": kind, "subject": subject, "distinct_values": sorted(vals), "sources": items[:6]})
        return conflicts

    def create_snapshot(self, snapshot_dir, keep=5):
        """Create a consistent SQLite backup snapshot for rollback."""
        sdir = Path(snapshot_dir)
        sdir.mkdir(parents=True, exist_ok=True)
        sid = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
        dest = sdir / f"saathi-{sid}.db"
        with self._lock:
            self.db.commit()
            dst = sqlite3.connect(dest)
            try:
                self.db.backup(dst)
            finally:
                dst.close()
        snaps = sorted(sdir.glob("saathi-*.db"))
        for old in snaps[:-keep]:
            old.unlink(missing_ok=True)
        return {"id": sid, "path": str(dest), "size_bytes": dest.stat().st_size}

    @staticmethod
    def list_snapshots(snapshot_dir):
        sdir = Path(snapshot_dir)
        if not sdir.exists():
            return []
        out = []
        for p in sorted(sdir.glob("saathi-*.db"), reverse=True):
            st = p.stat()
            out.append({"id": p.stem.removeprefix("saathi-"), "created": st.st_mtime, "size_bytes": st.st_size})
        return out

    def restore_snapshot(self, snapshot_dir, snapshot_id=None):
        """Restore the latest (or requested) DB snapshot into the live SQLite connection."""
        sdir = Path(snapshot_dir)
        snaps = sorted(sdir.glob("saathi-*.db"), reverse=True)
        if not snaps:
            raise FileNotFoundError("no snapshots available")
        target = next((p for p in snaps if p.stem == f"saathi-{snapshot_id}"), None) if snapshot_id else snaps[0]
        if target is None:
            raise FileNotFoundError(f"snapshot not found: {snapshot_id}")
        with self._lock:
            src = sqlite3.connect(target)
            try:
                src.backup(self.db)
            finally:
                src.close()
            self.db.commit()
        return {"id": target.stem.removeprefix("saathi-"), "restored_at": time.time()}
