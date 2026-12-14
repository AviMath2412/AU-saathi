from .models import Chunk


def _split_table(md: str, max_words: int):
    lines = md.split("\n")
    head, rows = lines[:2], lines[2:]
    parts, cur, n = [], [], 0
    for r in rows:
        w = len(r.split())
        if cur and n + w > max_words:
            parts.append("\n".join(head + cur)); cur, n = [], 0   # header row repeated on every part
        cur.append(r); n += w
    if cur:
        parts.append("\n".join(head + cur))
    return parts or [md]


def chunk_blocks(blocks, url, title, max_words=320):
    """Structure-aware: text grouped by section (and PDF page); each table is its own chunk and is never cut mid-row."""
    chunks, buf, buf_key, n = [], [], None, 0

    def flush():
        nonlocal buf, n
        if buf:
            sec, page = buf_key
            chunks.append(Chunk(url, title, sec, "text", "\n".join(buf), page))
        buf, n = [], 0

    for b in blocks:
        key = (b.section, b.page)
        if b.kind == "table":
            flush()
            parts = _split_table(b.text, max_words) if len(b.text.split()) > max_words * 2 else [b.text]
            chunks += [Chunk(url, title, b.section, "table", p, b.page) for p in parts]
            continue
        w = len(b.text.split())
        if buf and (key != buf_key or n + w > max_words):
            flush()
        buf_key = key
        buf.append(b.text); n += w
    flush()
    return chunks
