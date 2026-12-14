"""Concurrency / traffic-spike test against a running server (local or deployed). Reports MEASURED numbers.
   python eval/load_test.py --url http://localhost:8000 --n 200 --concurrency 40
Questions are made unique by default so the answer cache cannot flatter the numbers (use --cache to allow it)."""
import argparse, asyncio, json, random, time
import httpx

Q = ["What documents are required to open a digital savings account?", "digital savings account kholne ke liye kya documents chahiye?",
     "What is a beneficiary in banking?", "How do I apply for a cheque book online?", "How can I report an unauthorised transaction?",
     "savings account mein minimum balance kitna rakhna padta hai?", "What are the FD interest rates for senior citizens?",
     "Explain KYC in simple words", "Where can I find the schedule of charges?", "what is video banking and how do i use it"]


async def one(c, url, q, bust):
    q = f"{q} {random.randint(1000, 9999)}" if bust else q
    t0, first, final, status = time.time(), None, {}, 0
    try:
        async with c.stream("POST", f"{url}/v1/chat", json={"message": q}, timeout=60) as r:
            status = r.status_code
            if status == 200:
                ev = None
                async for line in r.aiter_lines():
                    if line.startswith("event: "):
                        ev = line[7:]
                    elif line.startswith("data: "):
                        if ev == "token" and first is None:
                            first = time.time() - t0
                        if ev == "final":
                            final = json.loads(line[6:])
    except Exception:
        status = -1
    return {"status": status, "total": time.time() - t0, "first": first, "degraded": final.get("degraded"), "cache": final.get("cache_hit")}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000"); ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--concurrency", type=int, default=20); ap.add_argument("--cache", action="store_true")
    a = ap.parse_args()
    sem = asyncio.Semaphore(a.concurrency)
    async with httpx.AsyncClient(limits=httpx.Limits(max_connections=a.concurrency + 5)) as c:
        async def run(i):
            async with sem:
                return await one(c, a.url, Q[i % len(Q)], not a.cache)
        t0 = time.time()
        res = await asyncio.gather(*[run(i) for i in range(a.n)])
        wall = time.time() - t0
    ok = [r for r in res if r["status"] == 200]
    pct = lambda xs, p: round(sorted(xs)[int(p * (len(xs) - 1))], 3) if xs else None
    print(json.dumps({"requests": a.n, "concurrency": a.concurrency, "wall_s": round(wall, 2), "throughput_rps": round(a.n / wall, 1),
                      "success_rate": round(len(ok) / a.n, 3), "http_429": sum(r["status"] == 429 for r in res), "errors": sum(r["status"] not in (200, 429) for r in res),
                      "total_s": {"p50": pct([r["total"] for r in ok], .5), "p95": pct([r["total"] for r in ok], .95)},
                      "first_token_s": {"p50": pct([r["first"] for r in ok if r["first"]], .5), "p95": pct([r["first"] for r in ok if r["first"]], .95)},
                      "degraded_to_extractive": sum(bool(r["degraded"]) for r in ok), "cache_hits": sum(bool(r["cache"]) for r in ok)}, indent=2))

asyncio.run(main())
