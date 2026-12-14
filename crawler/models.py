from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Block:
    kind: str            # "text" | "table"
    text: str
    section: str = ""    # heading path, e.g. "Savings Account > Eligibility"
    page: Optional[int] = None   # PDF page number (1-based)


@dataclass
class Extracted:
    title: str = ""
    canonical: str = ""
    description: str = ""
    lang: str = ""
    blocks: list = field(default_factory=list)
    pdf_links: list = field(default_factory=list)   # [(absolute_url, anchor_text)]

    @property
    def text(self):
        return "\n".join(b.text for b in self.blocks)

    @property
    def word_count(self):
        return len(self.text.split())


@dataclass
class Chunk:
    url: str
    title: str
    section: str
    kind: str
    text: str
    page: Optional[int] = None

    @property
    def anchor_url(self):
        return f"{self.url}#page={self.page}" if self.page else self.url

    @property
    def embed_text(self):
        head = " > ".join(x for x in (self.title, self.section) if x)
        return f"{head}\n{self.text}" if head else self.text
