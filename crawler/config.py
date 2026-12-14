"""Crawl policy. Everything here is configurable; the admin console will edit the deny/allow lists later."""
import os
import re

USER_AGENT = os.getenv("CRAWLER_UA", "AUSaathiBot/0.1 (AUreka 2026 hackathon prototype; team CyberTrons)")
SITE = "https://www.au.bank.in"
SITEMAPS = [f"{SITE}/sitemap-index.xml", f"{SITE}/sitemap.xml", f"{SITE}/blog-sitemap.xml"]
ALLOWED_HOSTS = set(os.getenv("ALLOWED_HOSTS", "www.au.bank.in,locate.au.bank.in").split(","))

# Transactional / non-informational paths must never reach the answer index.
DENY_PATTERNS = [re.compile(p, re.I) for p in (
    r"(^|/)(apply-now|netbanking|thankyou|checksum|login|otp)(/|$)",
    r"consent",
    r"^/sample-homepage",
    r"^/(api|bin)/",
    r"\.(jpg|jpeg|png|gif|svg|webp|mp4|zip|ico|css|js)$",
)]
MAX_PDF_BYTES = 15 * 1024 * 1024
