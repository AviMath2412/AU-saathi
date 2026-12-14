"""CLI:  python -m crawler.run --db data/saathi.db [--limit 40] [--force] [--discover-only] [--delay 1.0]"""
import argparse

from . import config
from .fetcher import Fetcher
from .pipeline import run_crawl
from .sitemap import discover
from .urls import canonicalize, is_allowed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/saathi.db")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--delay", type=float, default=1.0)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--discover-only", action="store_true")
    a = ap.parse_args()
    f = Fetcher(delay=a.delay)
    if a.discover_only:
        found = discover(f, config.SITEMAPS, canonicalize)
        ok = [u for u in found if is_allowed(u)[0]]
        print(f"discovered={len(found)} allowed={len(ok)} excluded={len(found) - len(ok)}")
        for u in sorted(ok)[:15]:
            print("  ", u)
        return
    run_crawl(a.db, f, limit=a.limit, force=a.force)


if __name__ == "__main__":
    main()
