"""HTML -> structured blocks. Tuned on AU's real page anatomy: mega-menus + breadcrumbs BEFORE the <h1>, marketing/blog/footer
sections AFTER the content, icon-font words, 'See more' toggles, and modal text duplicated several times."""
import re
from urllib.parse import urljoin

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .models import Block, Extracted

_DROP_TAGS = ["script", "style", "noscript", "nav", "footer", "aside", "svg", "iframe", "select", "template"]
_NOISE_HINT = re.compile(r"(cookie|breadcrumb|chatbot|chat-bot|popup|modal|social|share-|app-banner|feedback|newsletter|megamenu|navbar|skip-)", re.I)
_NOISE_TEXT = re.compile(r"^(try saying something|search by filters|personal assistance|no spam|customer support|24x7 help|apply now|know more|"
                         r"read more|see more|see all|open account|clear all|clear all apply|cancel|login|top searches|check black.*|download the app|"
                         r"download au 0101 - digital banking app|registered with dicgc|pci dss security compliant|©\s*copyright.*|"
                         r"account type|showing results for|\d+\s*min read(\s*•.*)?|"
                         r"how did you like this blog\??|was this (helpful|useful)\??|share this (blog|article)|no results found)$", re.I)
_HARD_STOP = re.compile(r"^(important links|explore more|popular searches|category list|download au 0101|more product\(s\) like this)", re.I)
_SKIP_SECTION = re.compile(r"^(why au|more from the world of au|au blogs|great things are best enjoyed|search by filters|quick links|"
                           r"people with similar interests also read:?|get higher interest rates with au bank|not sure which product|"
                           r"bank anywhere anytime|doorstep cash and cheque)", re.I)
_ICON_WORD = re.compile(r"^[a-z0-9_]+$")         # material-icon ligature names rendered as text: 'accountbalance', 'qrcode'
_WS = re.compile(r"\s+")
_SEL = "h1,h2,h3,h4,h5,p,li,table,dt,dd,summary,[aria-expanded],div,span"
_BLOCK = "p,li,table,h1,h2,h3,h4,h5,h6,ul,ol,div,section,article,form,button,select,dl,header,footer,nav"
_HANDLED = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "dt", "dd", "summary", "button", "a"}
_FIXES = (("Eligibilty", "Eligibility"), ("Maintainence", "Maintenance"))


def _clean(s):
    s = re.sub(r":\s*\*\*", ":", s or "")          # literal markdown asterisks in AU blog copy
    for a, b in _FIXES:
        s = s.replace(a, b)
    return _WS.sub(" ", s).strip()


def _in_table(node):
    p = node.parent
    while p is not None:
        if p.tag == "table":
            return True
        p = p.parent
    return False


def _humanize(slug):
    return " ".join(w.upper() if w in ("nre", "nro", "cs", "sa", "au", "bsbda") else w.capitalize() for w in slug.split("-"))


def _scope(n, labels):
    """AU-style components: nearest [data-service-id] ancestor = which account; nearest *accordion-item* = which fee section."""
    acct = sec = None
    p = n
    for _ in range(40):
        p = p.parent
        if p is None:
            break
        a = p.attributes
        if acct is None and a.get("data-service-id"):
            acct = labels.get(a["data-service-id"]) or _humanize(a["data-service-id"])
        if sec is None and "accordion-item" in (a.get("class") or ""):
            t = p.css_first("[class*=accordion-title]")
            sec = _clean(t.text()) if t else None
        if acct and sec:
            break
    return [x for x in (acct, sec) if x]


def _has_block_desc(n):
    for d in n.css(_BLOCK):          # lexbor's css() also returns the node itself when it matches
        if d != n:
            return True
    return False


def _handled_anc(n):
    p = n.parent
    while p is not None:
        if p.tag in _HANDLED:
            return True
        p = p.parent
    return False


def _link_only(n, txt):
    anchors = n.css("a")
    return bool(anchors) and sum(len(_clean(a.text())) for a in anchors) >= 0.85 * max(1, len(txt))


def _table_ctx(n, tree):
    """Which account / tab / heading does this table belong to? (caption, tab label via aria, or short preceding text)."""
    try:
        cap = n.css_first("caption")
        if cap and _clean(cap.text()):
            return _clean(cap.text())[:100]
        p = n
        for _ in range(8):
            p = p.parent
            if p is None:
                break
            a = p.attributes
            lab = a.get("aria-label") or a.get("data-tab-title") or a.get("data-title") or a.get("data-tab-name")
            if lab and 2 < len(lab) < 100:
                return _clean(lab)
            lb = (a.get("aria-labelledby") or "").split()
            if lb:
                el = tree.css_first(f"[id='{lb[0]}']")
                if el and _clean(el.text()):
                    return _clean(el.text())[:100]
        s, hops = n.prev, 0
        while s is not None and hops < 3:
            t = _clean(s.text()) if s.tag not in ("-text", "#text") else ""
            if 3 < len(t) <= 120:
                return t
            s, hops = s.prev, hops + 1
    except Exception:
        pass
    return ""


def _table_md(table):
    rows = []
    for tr in table.css("tr"):
        cells = [_clean(c.text(separator=" ")) for c in tr.css("th,td")]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    w = max(len(r) for r in rows)
    rows = [r + [""] * (w - len(r)) for r in rows]
    return "\n".join(["| " + " | ".join(rows[0]) + " |", "|" + "---|" * w] + ["| " + " | ".join(r) + " |" for r in rows[1:]])


def extract_html(body: bytes, base_url: str) -> Extracted:
    tree = HTMLParser(body.decode("utf-8", errors="replace"))
    ex = Extracted()
    for a in tree.css("a[href]"):      # PDFs are collected from the whole document (disclosures often hide in footers)
        href = a.attributes.get("href") or ""
        if re.search(r"\.pdf(\?|#|$)", href, re.I):
            ex.pdf_links.append((urljoin(base_url, href), _clean(a.text())))
    can = tree.css_first("link[rel=canonical]")
    ex.canonical = (can.attributes.get("href") if can else "") or ""
    desc = tree.css_first("meta[name=description]")
    ex.description = _clean(desc.attributes.get("content")) if desc else ""
    html = tree.css_first("html")
    ex.lang = (html.attributes.get("lang") if html else "") or ""
    labels = {}
    for el in tree.css("[data-service-id]"):
        sid = el.attributes.get("data-service-id")
        txt = _clean(el.attributes.get("data-original-text") or (el.text() if el.tag in ("li", "option", "button", "a") else ""))
        if sid and txt and len(txt) < 100:
            labels.setdefault(sid, txt)
    tree.strip_tags(_DROP_TAGS)
    for n in tree.css("[class],[id]"):
        hint = f"{n.attributes.get('class') or ''} {n.attributes.get('id') or ''}"
        if _NOISE_HINT.search(hint) and not n.css_first("h1") and len(n.text()) < 600:
            n.decompose()
    h1 = tree.css_first("h1")
    t = tree.css_first("title")
    ex.title = _clean(h1.text()) if h1 else (_clean(t.text()).split("|")[0].strip() if t else "")
    root = tree.css_first("main") or tree.css_first("[role=main]") or tree.body
    if root is None:
        return ex
    nodes = root.css(_SEL)
    start = 0
    if h1 is not None:                  # everything before the page title is menu / breadcrumb chrome
        for i, n in enumerate(nodes):
            if n == h1:
                start = i + 1
                break
    consumed = set()
    path, last, seen, skip_level = [""], None, set(), None   # index 0 = h1 level (the title), so h2s are siblings
    for n in nodes[start:]:
        tag = n.tag
        if tag in ("div", "span"):
            if n.mem_id in consumed or _handled_anc(n) or _in_table(n) or _has_block_desc(n):
                continue                                   # a container (its parts are visited on their own) or already handled
            cls = (n.attributes.get("class") or "").lower()
            if n.attributes.get("data-service-id") is not None or any(k in cls for k in ("accordion-title", "accordion-header", "dropdown", "popup")):
                consumed.update(d.mem_id for d in n.css("*"))
                continue
            kids = [c for c in n.iter()]
            if 2 <= len(kids) <= 3 and not _clean(n.text(deep=False)) and all(_clean(k.text()) for k in kids):
                txt = ": ".join(_clean(k.text(separator=" ")) for k in kids)     # name/value rows: 'Personal accident cover: ₹2,00,000'
            else:
                txt = _clean(n.text(separator=" "))
            consumed.update(d.mem_id for d in n.css("*"))
            if len(txt) > 400 or not txt:
                continue
            if _link_only(n, txt) or len(txt) < 3 or _NOISE_TEXT.match(txt) or _ICON_WORD.match(txt) or txt == last or txt.lower() in seen:
                continue
            if skip_level is not None:
                continue
            seen.add(txt.lower()); last = txt
            sec = " > ".join([p for p in path if p] + _scope(n, labels))
            ex.blocks.append(Block("text", txt, sec))
            continue
        if n.attributes.get("data-service-id") is not None:
            continue
        if tag != "table" and _in_table(n):
            continue
        if tag == "li" and any(d != n for d in n.css("li")):
            continue
        txt = _table_md(n) if tag == "table" else _clean(n.text(separator=" "))
        if tag in ("h1", "h2", "h3", "h4", "h5"):
            lvl = int(tag[1])
            if _HARD_STOP.match(txt):
                break
            if skip_level is not None and lvl <= skip_level:
                skip_level = None
            if skip_level is None and _SKIP_SECTION.match(txt):
                skip_level = lvl
            path = path[: lvl - 1] + [txt]
            continue
        if skip_level is not None:
            continue
        if tag not in ("summary", "table") and n.attributes.get("aria-expanded") is not None and not txt.endswith("?"):
            continue
        if tag in ("li", "p") and _link_only(n, txt):
            continue
        if len(txt) < 3 or _NOISE_TEXT.match(txt) or _ICON_WORD.match(txt) or txt == last:
            continue
        key = txt.lower()
        if tag != "table" and key in seen:
            continue                    # modal / mobile duplicates
        seen.add(key)
        last = txt
        scope = _scope(n, labels)
        sec = " > ".join([p for p in path if p] + scope)
        if tag == "table" and not scope:
            ctx = _table_ctx(n, tree)
            if ctx and ctx not in sec:
                sec = f"{sec} > {ctx}" if sec else ctx
        ex.blocks.append(Block("table" if tag == "table" else "text", txt, sec))
    return ex
