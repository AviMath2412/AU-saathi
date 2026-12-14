"""Hybrid retrieval: BM25 (SQLite FTS5) + dense vectors -> Reciprocal Rank Fusion -> per-URL diversity cap."""
from dataclasses import dataclass

import numpy as np

from crawler.store import Store

from .embed import get_embedder
from .text import LEXICON, TOKEN, content_terms, expand, repair, stem


@dataclass
class Hit:
    id: int
    url: str
    anchor_url: str
    title: str
    section: str
    kind: str
    text: str
    score: float = 0.0
    coverage: float = 0.0


class Retriever:
    def __init__(self, db_path, embedder=None):
        self.store = Store(db_path)
        self.emb = embedder or get_embedder()
        self.reload()

    def reload(self):
        rows = self.store.all_chunks()
        self.rows = {r["id"]: r for r in rows}
        self.ids = [r["id"] for r in rows]
        self.mat = self.emb.encode([r["embed_text"] for r in rows]) if rows else np.zeros((0, 1), dtype=np.float32)
        vocab = {}
        for r in rows:
            for w in TOKEN.findall(r["text"].lower()):
                vocab[w] = vocab.get(w, 0) + 1
        self.vocab = {w for w, c in vocab.items() if c >= 1 and len(w) > 2}
        self.chunk_terms = {r["id"]: {stem(w) for w in TOKEN.findall((r["title"] + " " + r["section"] + " " + r["text"]).lower())} for r in rows}

    def prepare(self, query):
        terms = expand(repair(content_terms(query), self.vocab))
        return terms

    def search(self, query, k=6, per_url=4, extra_queries=()):
        lists = []
        exp_all = []
        for q in [query, *extra_queries]:
            terms = self.prepare(q)
            exp_all.extend(terms)
            lists.append([i for i, _ in self.store.bm25_ids(terms, 60)])
            if len(self.ids):
                sims = self.mat @ self.emb.encode([" ".join(terms) or q], kind="query")[0]
                top = np.argsort(-sims)[:60]
                lists.append([self.ids[j] for j in top if sims[j] > 0.05])
        score = {}
        for lst in lists:
            for rank, cid in enumerate(lst):
                score[cid] = score.get(cid, 0.0) + 1.0 / (60 + rank)      # Reciprocal Rank Fusion, k=60
        qterms = {stem(LEXICON.get(w, w)) for w in repair(content_terms(query), self.vocab)}
        q_low = (query + " " + " ".join(exp_all)).lower()
        for cid in list(score):
            r = self.rows[cid]
            sec_low = (r["title"] + " " + r["section"]).lower()
            sec_terms = {stem(w) for w in TOKEN.findall(sec_low)}
            if qterms and sec_terms:
                score[cid] += 0.008 * (len(qterms & sec_terms) / len(qterms))
            for phrase in ("value savings", "digital savings", "salary account", "senior citizen", "women savings", "video kyc"):
                if (phrase in q_low or all(w in q_low for w in phrase.split())) and phrase in sec_low:
                    score[cid] += 0.015
            if r["kind"] == "table" and any(w in q_low for w in ("rate", "interest", "fee", "charge", "balance", "amb", "fd", "deposit")):
                score[cid] += 0.006
        hits, per = [], {}
        for cid, sc in sorted(score.items(), key=lambda x: -x[1]):
            r = self.rows[cid]
            if per.get(r["url"], 0) >= per_url:
                continue
            per[r["url"]] = per.get(r["url"], 0) + 1
            cov = len(qterms & self.chunk_terms[cid]) / len(qterms) if qterms else 0.0
            hits.append(Hit(cid, r["url"], r["anchor_url"], r["title"], r["section"], r["kind"], r["text"], sc, cov))
            if len(hits) >= k:
                break
        return hits
