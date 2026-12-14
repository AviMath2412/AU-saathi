import io

import pdfplumber

from .models import Block


def _md(rows):
    rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in rows if r and any(c for c in r)]
    if not rows:
        return ""
    w = max(len(r) for r in rows)
    rows = [r + [""] * (w - len(r)) for r in rows]
    return "\n".join(["| " + " | ".join(rows[0]) + " |", "|" + "---|" * w] + ["| " + " | ".join(r) + " |" for r in rows[1:]])


def extract_pdf(data: bytes):
    """Layout-aware: tables become atomic table blocks, remaining text is kept per page. Returns (title, blocks)."""
    blocks, title = [], ""
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        title = ((pdf.metadata or {}).get("Title") or "").strip()
        for i, page in enumerate(pdf.pages, start=1):
            tables = page.find_tables()
            boxes = [t.bbox for t in tables]

            def outside(o, boxes=boxes):
                if o.get("object_type") != "char":
                    return True
                cx, cy = (o["x0"] + o["x1"]) / 2, (o["top"] + o["bottom"]) / 2
                return not any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in boxes)

            text = (page.filter(outside).extract_text() or "").strip()
            if text:
                if not title:
                    title = text.splitlines()[0][:120]
                blocks.append(Block("text", text, f"Page {i}", i))
            for t in tables:
                md = _md(t.extract())
                if md:
                    blocks.append(Block("table", md, f"Page {i}", i))
    return title, blocks
