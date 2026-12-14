import re
from urllib.parse import urlsplit, urlunsplit

from .config import ALLOWED_HOSTS, DENY_PATTERNS

# AEM exposes the same page as /x, /x.html and /content/aubank/in/en/x, plus tracking/lang query params.
_AEM_PREFIX = re.compile(r"^/content/aubank/in/en(?=/|$)")


def canonicalize(url: str) -> str:
    s = urlsplit(url.strip())
    path = _AEM_PREFIX.sub("", s.path) or "/"
    if path.endswith(".html"):
        path = path[:-5]
    if len(path) > 1:
        path = path.rstrip("/")
    return urlunsplit(("https", s.netloc.lower(), path, "", ""))


def is_allowed(url: str):
    """Returns (ok, reason)."""
    s = urlsplit(url)
    if s.netloc.lower() not in ALLOWED_HOSTS:
        return False, "host_not_allowed"
    for p in DENY_PATTERNS:
        if p.search(s.path):
            return False, f"denied:{p.pattern[:30]}"
    return True, ""


def page_type(url: str) -> str:
    p = urlsplit(url).path.lower()
    if p.endswith(".pdf"):
        return "pdf"
    for key, t in (("/blogs", "blog"), ("interest-rates", "rates"), ("service-fee", "fees"), ("glossary", "glossary"),
                   ("faq", "faq"), ("safe-banking", "security"), ("/personal-banking/", "product"),
                   ("/business-banking/", "product"), ("/branch", "locator")):
        if key in p:
            return t
    return "page"
