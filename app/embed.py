"""Embedders. 'ngram' = dependency-free hashed char n-grams (typo/Hinglish tolerant, works offline).
'e5' = multilingual-e5-small via sentence-transformers (free, CPU). Select with EMBEDDER=e5."""
import hashlib
import os
import re

import numpy as np

DIM = 1024


class NgramEmbedder:
    name = "ngram"

    def encode(self, texts, kind="passage"):
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        for i, t in enumerate(texts):
            t = " " + re.sub(r"\s+", " ", t.lower()) + " "
            for n in (3, 4, 5):
                for j in range(len(t) - n + 1):
                    h = int.from_bytes(hashlib.blake2b(t[j:j + n].encode(), digest_size=8).digest(), "big")
                    out[i, h % DIM] += 1.0 if (h >> 63) & 1 else -1.0
            nrm = np.linalg.norm(out[i])
            if nrm:
                out[i] /= nrm
        return out


class E5Embedder:
    name = "e5"

    def __init__(self, model="intfloat/multilingual-e5-small"):
        from sentence_transformers import SentenceTransformer
        self.m = SentenceTransformer(model)

    def encode(self, texts, kind="passage"):
        pre = "query: " if kind == "query" else "passage: "
        return self.m.encode([pre + t for t in texts], normalize_embeddings=True, batch_size=32, show_progress_bar=False).astype(np.float32)


def get_embedder():
    return E5Embedder() if os.getenv("EMBEDDER", "ngram").lower() == "e5" else NgramEmbedder()
