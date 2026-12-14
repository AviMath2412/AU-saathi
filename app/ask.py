"""Debug one question end to end:   python -m app.ask "who is eligible for a digital savings account?"
   python -m app.ask --check-llm          # raw provider call: shows the real HTTP status/body when the LLM 'fails'
   python -m app.ask "..." --no-llm       # extractive mode only"""
import argparse
import sys

from .engine import Engine
from .llm import LLMClient, get_llm
from .retrieval import Retriever


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?"); ap.add_argument("--db", default="data/saathi.db")
    ap.add_argument("--no-llm", action="store_true"); ap.add_argument("--check-llm", action="store_true")
    a = ap.parse_args()
    if a.check_llm:
        p = get_llm().primary
        if p is None:
            sys.exit("No provider configured: set LLM_PROVIDER and the key in .env")
        try:
            print(p.name, "->", repr(p.generate("Reply with the single word OK.", "ping")))
        except Exception as e:
            r = getattr(e, "response", None)
            print("FAILED:", type(e).__name__, getattr(r, "status_code", ""), (r.text[:400] if r is not None else e))
        return
    eng = Engine(Retriever(a.db), LLMClient(None) if a.no_llm else get_llm())
    print("\n-- retrieval (hybrid, before LLM) --")
    for i, h in enumerate(eng.r.search(a.question, k=6), 1):
        print(f"{i}. cov={h.coverage:.2f} rrf={h.score:.4f} {h.anchor_url}\n   [{h.kind}] {h.section[-80:]!r} :: {h.text[:110]!r}")
    res = eng.answer("cli", a.question)
    print(f"\n-- answer -- route={res['route']} lang={res['lang']} mode={res['mode']} degraded={res['degraded']} ms={res['latency_ms']}")
    print(res["answer"])
    for c in res["citations"]:
        print("  cite:", c["id"], c["url"])
    print("retrieval:", res.get("retrieval"), "| llm_last_error:", eng.llm.last_error)


if __name__ == "__main__":
    main()
