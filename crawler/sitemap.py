from lxml import etree


def parse_sitemap(xml: bytes):
    """Returns ("index"|"urlset", [(loc, lastmod|None)])."""
    root = etree.fromstring(xml, parser=etree.XMLParser(recover=True, resolve_entities=False))
    kind = "index" if etree.QName(root).localname == "sitemapindex" else "urlset"
    out = []
    for el in root:
        loc = "".join(el.xpath("./*[local-name()='loc']/text()")).strip()
        lm = "".join(el.xpath("./*[local-name()='lastmod']/text()")).strip() or None
        if loc:
            out.append((loc, lm))
    return kind, out


def discover(fetcher, roots, canon, max_depth=3, log=print):
    """Walks sitemap indexes recursively. Returns {canonical_url: lastmod}."""
    found, seen = {}, set()

    def walk(url, depth):
        if url in seen or depth > max_depth:
            return
        seen.add(url)
        r = fetcher.get(url)
        if r.error or r.status != 200:
            log(f"[sitemap] skip {url}: {r.error or r.status}")
            return
        kind, items = parse_sitemap(r.body)
        for loc, lm in items:
            if kind == "index":
                walk(loc, depth + 1)
            else:
                c = canon(loc)
                if c not in found or (lm and (found[c] or "") < lm):
                    found[c] = lm
    for root in roots:
        walk(root, 0)
    return found
