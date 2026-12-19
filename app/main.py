"""FastAPI service. Versioned API: /v1/chat (SSE), /v1/search, /v1/feedback, /v1/admin/*. Run: uvicorn app.main:app"""
import asyncio
import hashlib
import json
import logging
import os
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from crawler.store import Store

from .engine import MIN_COVERAGE, Engine
from .llm import get_llm
from .retrieval import Retriever

log = logging.getLogger("saathi")
logging.basicConfig(level=logging.INFO, format="%(message)s")
ROOT = Path(__file__).resolve().parent.parent
DB = os.getenv("DB_PATH", str(ROOT / "data" / "saathi.db"))
SNAPSHOT_DIR = os.getenv("SNAPSHOT_DIR", str(ROOT / "data" / "snapshots"))
CONFIG_PATH = Path(os.getenv("RUNTIME_CONFIG_PATH", str(ROOT / "data" / "runtime_config.json")))
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
RATE = int(os.getenv("RATE_LIMIT_PER_MIN", "200"))     # per IP; raise it for a load test from a single machine
TRUSTED_PROXIES = {v.strip() for v in os.getenv("TRUSTED_PROXY_IPS", "").split(",") if v.strip()}

_state = {}
_hits = defaultdict(deque)
_jobs = {}
_DEFAULT_CONFIG = {
    "min_coverage": MIN_COVERAGE,
    "auto_refresh_hours": float(os.getenv("AUTO_REFRESH_HOURS", "24")),
    "rate_limit_per_min": RATE,
    "widget": {
        "title": "AU Saathi",
        "primary_color": "#4B1F82",
        "accent_color": "#F58220",
        "position": "bottom-right",
        "default_lang": "en",
        "voice_enabled": True,
    },
}


def _load_config():
    cfg = json.loads(json.dumps(_DEFAULT_CONFIG))
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            cur = saved.get("current", saved)
            for k in ("min_coverage", "auto_refresh_hours", "rate_limit_per_min"):
                if k in cur:
                    cfg[k] = cur[k]
            if isinstance(cur.get("widget"), dict):
                cfg["widget"].update(cur["widget"])
        except Exception as exc:
            log.warning("config_load_error %s", exc)
    return cfg


_config_history = []
_config = _load_config()


def _save_config(prev_cfg):
    _config_history.append({"ts": time.time(), "config": prev_cfg})
    del _config_history[:-10]
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps({"current": _config, "previous": _config_history[-1]["config"]}, indent=2), encoding="utf-8")


def engine() -> Engine:
    if "e" not in _state:
        _state["e"] = Engine(Retriever(DB), get_llm(), min_coverage=float(_config["min_coverage"]))
    return _state["e"]


def _run_refresh_sync(trigger="admin"):
    st = engine().r.store
    snap = st.create_snapshot(SNAPSHOT_DIR)
    if os.getenv("CRAWL_MODE", "local") == "live":
        from crawler.fetcher import Fetcher
        from crawler.pipeline import run_crawl
        stats = run_crawl(DB, Fetcher(), trigger=trigger, log=lambda *_: None)
    else:
        from crawler.local import ingest_dir
        stats = ingest_dir(DB, os.getenv("LOCAL_DIR", str(ROOT / "data")), log=lambda *_: None)
    engine().r.reload()
    engine().cache.clear()
    return {"snapshot": snap["id"], "stats": {k: v for k, v in stats.items() if isinstance(v, int)}}


async def _auto_refresh_loop():
    while True:
        await asyncio.sleep(900)
        hours = float(_config.get("auto_refresh_hours", 0))
        if hours <= 0:
            continue
        try:
            st = engine().r.store
            last = st.db.execute("SELECT MAX(finished) FROM crawl_runs WHERE finished IS NOT NULL").fetchone()[0]
            if not last or (time.time() - last) >= hours * 3600:
                log.info(json.dumps({"evt": "auto_refresh_start", "hours": hours}))
                res = await asyncio.get_running_loop().run_in_executor(None, lambda: _run_refresh_sync("scheduled_24h"))
                log.info(json.dumps({"evt": "auto_refresh_done", **res}))
        except Exception as exc:
            log.warning("auto_refresh_error %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_auto_refresh_loop()) if float(_config.get("auto_refresh_hours", 0)) > 0 else None
    try:
        yield
    finally:
        if task:
            task.cancel()


app = FastAPI(title="AU Saathi API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","), allow_methods=["*"], allow_headers=["*"])


def rate_limit(request: Request):
    client_host = request.client.host if request.client else None
    ip = client_host or "?"
    if client_host in TRUSTED_PROXIES:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            ip = forwarded.split(",")[0].strip()
    q, now = _hits[ip], time.time()
    while q and now - q[0] > 60:
        q.popleft()
    limit = int(_config.get("rate_limit_per_min", RATE))
    if len(q) >= limit:
        raise HTTPException(429, "Too many requests", headers={"Retry-After": "10"})
    q.append(now)


def admin(x_admin_token: str = Header(default="")):
    if not ADMIN_TOKEN or x_admin_token != ADMIN_TOKEN:
        raise HTTPException(401, "admin token required")


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)
    session_id: str | None = None
    lang: str | None = None


def sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/healthz")
@app.get("/v1/health")
def healthz():
    e = engine()
    return {"ok": True, "version": "1.0.0", "chunks": len(e.r.ids), "llm": getattr(e.llm.primary, "name", "extractive-only"), "llm_last_error": e.llm.last_error}


@app.get("/v1/widget/config")
def widget_config():
    return _config["widget"]


@app.post("/v1/chat", dependencies=[Depends(rate_limit)])
async def chat(body: ChatIn):
    sid = body.session_id or uuid.uuid4().hex

    async def stream():
        loop = asyncio.get_running_loop()
        res = await loop.run_in_executor(None, lambda: engine().answer(sid, body.message, body.lang))
        log.info(json.dumps({"evt": "chat", "sid": hashlib.sha256(sid.encode()).hexdigest()[:10], "route": res["route"], "lang": res["lang"],
                             "mode": res["mode"], "abstained": res["abstained"], "pii": res["pii"], "ms": res["latency_ms"]}))
        yield sse("meta", {"session_id": sid, "route": res["route"], "lang": res["lang"]})
        words = res["answer"].split(" ")          # only validated text is ever streamed
        for i in range(0, len(words), 3):
            yield sse("token", {"t": " ".join(words[i:i + 3]) + " "})
        yield sse("final", {**{k: res[k] for k in ("citations", "suggestions", "warnings", "abstained", "mode", "route", "latency_ms", "degraded")}, "cache_hit": res.get("cache_hit", False)})
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/v1/search", dependencies=[Depends(rate_limit)])
def search(body: ChatIn):
    hits = engine().r.search(body.message, k=8)
    return {"results": [{"title": h.title, "url": h.anchor_url, "section": h.section, "snippet": h.text[:220]} for h in hits]}


class Feedback(BaseModel):
    session_id: str
    rating: int = Field(ge=-1, le=1)
    comment: str = Field(default="", max_length=300)


@app.post("/v1/feedback", dependencies=[Depends(rate_limit)])
def feedback(f: Feedback):
    from .guard import redact
    p = ROOT / "data" / "feedback.jsonl"
    p.parent.mkdir(exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": time.time(), "sid": hashlib.sha256(f.session_id.encode()).hexdigest()[:10], "rating": f.rating,
                             "comment": redact(f.comment)[0]}) + "\n")
    return {"ok": True}


@app.get("/v1/admin/crawls", dependencies=[Depends(admin)])
def crawls():
    st = engine().r.store
    runs = [dict(r) for r in st.db.execute("SELECT * FROM crawl_runs ORDER BY id DESC LIMIT 10")]
    bad = [dict(r) for r in st.db.execute("SELECT url,error,fail_count,last_crawled FROM pages WHERE status='error' ORDER BY last_crawled DESC LIMIT 50")]
    last = st.db.execute("SELECT MAX(finished) FROM crawl_runs WHERE finished IS NOT NULL").fetchone()[0]
    stale = st.stale_pages(float(_config.get("auto_refresh_hours", 24)) or 24.0)
    conflicts = st.detect_conflicts()
    snapshots = Store.list_snapshots(SNAPSHOT_DIR)
    return {"last_success": last, "stats": st.stats(), "runs": runs, "failures": bad,
            "stale_pages": stale, "conflicts": conflicts, "snapshots": snapshots, "jobs": _jobs}


@app.post("/v1/admin/refresh", dependencies=[Depends(admin)])
def refresh():
    """On-demand refresh with pre-update DB snapshot for rollback."""
    job = uuid.uuid4().hex[:8]
    _jobs[job] = {"status": "running", "started": time.time()}

    def work():
        try:
            res = _run_refresh_sync("admin")
            _jobs[job] = {"status": "done", "finished": time.time(), **res}
        except Exception as ex:
            _jobs[job] = {"status": "failed", "error": str(ex)}
    threading.Thread(target=work, daemon=True).start()
    return {"job": job}


class RollbackIn(BaseModel):
    snapshot_id: str | None = None


@app.post("/v1/admin/rollback", dependencies=[Depends(admin)])
def rollback(body: RollbackIn = RollbackIn()):
    st = engine().r.store
    try:
        res = st.restore_snapshot(SNAPSHOT_DIR, body.snapshot_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc))
    engine().r.reload()
    engine().cache.clear()
    log.info(json.dumps({"evt": "admin_rollback", **res}))
    return {"ok": True, **res, "stats": st.stats()}


class ConfigIn(BaseModel):
    min_coverage: float | None = Field(default=None, ge=0.05, le=0.95)
    auto_refresh_hours: float | None = Field(default=None, ge=0.0, le=168.0)
    rate_limit_per_min: int | None = Field(default=None, ge=10, le=100000)
    widget: dict | None = None
    rollback: bool = False


@app.get("/v1/admin/config", dependencies=[Depends(admin)])
def get_config():
    return {"current": _config, "can_rollback": bool(_config_history)}


@app.post("/v1/admin/config", dependencies=[Depends(admin)])
def update_config(body: ConfigIn):
    prev = json.loads(json.dumps(_config))
    if body.rollback:
        if not _config_history:
            raise HTTPException(404, "no previous configuration to roll back to")
        restored = _config_history.pop()["config"]
        _config.clear()
        _config.update(restored)
    else:
        if body.min_coverage is not None:
            _config["min_coverage"] = body.min_coverage
        if body.auto_refresh_hours is not None:
            _config["auto_refresh_hours"] = body.auto_refresh_hours
        if body.rate_limit_per_min is not None:
            _config["rate_limit_per_min"] = body.rate_limit_per_min
        if body.widget:
            _config["widget"].update({k: v for k, v in body.widget.items() if k in _DEFAULT_CONFIG["widget"]})
        _save_config(prev)
    engine().min_coverage = float(_config["min_coverage"])
    engine().cache.clear()
    log.info(json.dumps({"evt": "config_updated", "rollback": body.rollback}))
    return {"ok": True, "current": _config}


@app.get("/v1/admin/metrics", dependencies=[Depends(admin)])
def admin_metrics():
    e = engine()
    st = e.r.store
    snap = e.metrics_snapshot()
    last = st.db.execute("SELECT MAX(finished) FROM crawl_runs WHERE finished IS NOT NULL").fetchone()[0]
    stale = st.stale_pages(float(_config.get("auto_refresh_hours", 24)) or 24.0)
    conflicts = st.detect_conflicts()
    fb = {"up": 0, "down": 0, "total": 0}
    fb_path = ROOT / "data" / "feedback.jsonl"
    if fb_path.exists():
        for line in fb_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line).get("rating", 0)
                    fb["total"] += 1
                    if r > 0:
                        fb["up"] += 1
                    elif r < 0:
                        fb["down"] += 1
                except Exception:
                    pass
    alerts = []
    if snap["llm"]["circuit_open"]:
        alerts.append({"level": "warning", "msg": "LLM circuit breaker open (serving verified extractive answers)"})
    if stale:
        alerts.append({"level": "info", "msg": f"{len(stale)} indexed page(s) older than refresh threshold or failed"})
    if conflicts:
        alerts.append({"level": "warning", "msg": f"{len(conflicts)} potential content/date conflict(s) detected"})
    return {**snap, "index": st.stats(), "last_refresh": last, "feedback": fb, "alerts": alerts}


if (ROOT / "widget").exists():
    app.mount("/widget", StaticFiles(directory=ROOT / "widget"), name="widget")


@app.get("/")
def root():
    return RedirectResponse("/demo")


@app.get("/demo")
def demo():
    return FileResponse(ROOT / "demo" / "index.html")


@app.get("/admin")
def admin_ui():
    return FileResponse(ROOT / "demo" / "admin.html")
