"""Draft benchmark questions from YOUR index using the free LLM. You review and edit before using them.
   python eval/gen_candidates.py --db data/saathi.db --n 80 --out eval/candidates.jsonl
Each passage yields an English and a Hinglish question. must_include phrases are verified to occur in the passage.
Caveat to state in the report: generated questions are answerable by construction, so mix in hand-written ones."""
import argparse, json, random, re, sys, time
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.llm import get_llm      # noqa: E402
from crawler.store import Store  # noqa: E402

SYSTEM = "You write evaluation questions for a bank website assistant. Output ONLY one JSON object, no prose."
USER = """PASSAGE (page: {url}, section: {section}):
{text}

Return JSON: {{"answerable": true/false, "q_en": "a natural customer question answered ONLY by this passage (never mention 'passage' or 'section')",
"q_hinglish": "the same question in casual Hindi written in Latin script, optionally with one small typo",
"must_include": ["2-3 short exact phrases (max 4 words each) copied from the passage that a correct answer must contain"]}}
Set answerable false if the passage is navigation, marketing fluff or too vague to ask about."""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/saathi.db"); ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--out", default="eval/candidates.jsonl"); ap.add_argument("--per-page", type=int, default=6); ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    llm = get_llm()
    if getattr(llm.primary, "name", None) is None:
        sys.exit("No LLM configured: set LLM_PROVIDER and the API key in .env first.")
    rows = [r for r in Store(a.db).all_chunks() if len(r["text"].split()) >= 20]
    random.Random(a.seed).shuffle(rows)
    per, out, made = {}, [], 0
    for r in rows:
        if made >= a.n:
            break
        if per.get(r["url"], 0) >= a.per_page:
            continue
        txt, degraded = llm.generate(SYSTEM, USER.format(url=r["url"], section=r["section"], text=r["text"][:1800]))
        if degraded:
            sys.exit("LLM call failed (rate limit or key). Wait a minute and re-run.")
        m = re.search(r"\{.*\}", txt, re.S)
        try:
            j = json.loads(m.group(0))
        except Exception:
            continue
        if not j.get("answerable"):
            continue
        keep = [p for p in j.get("must_include", []) if isinstance(p, str) and p.lower() in r["text"].lower()]
        if not keep:
            continue
        per[r["url"]] = per.get(r["url"], 0) + 1
        made += 1
        gold = urlsplit(r["url"]).path
        for lang, key in (("en", "q_en"), ("hinglish", "q_hinglish")):
            if j.get(key):
                out.append({"id": f"gen-{made}-{lang}", "cat": "table" if r["kind"] == "table" else "generated", "lang": lang, "q": j[key],
                            "expect": "answer", "gold_urls": [gold], "must_include": keep, "_chunk": r["id"]})
        time.sleep(0.6)
    Path(a.out).write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out), encoding="utf-8")
    print(f"wrote {len(out)} candidate questions from {made} passages to {a.out}. Review them, delete bad ones, then append to eval/questions.jsonl")


if __name__ == "__main__":
    main()
