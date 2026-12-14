"""LLM providers behind one interface. Free options: Gemini (AI Studio free tier), Groq free tier, local Ollama.
Final deployment: Bedrock (hackathon sandbox). Wrapper adds timeout, retry, circuit breaker and an extractive fallback."""
import logging
import os
import re
import threading
import time
from collections import deque

import httpx


class StubLLM:
    """Offline extractive 'model': returns the best-matching LINES of the best-matching chunks, with citation ids.
    Always grounded by construction. Used for tests and as the degraded-mode fallback."""
    name = "extractive"

    def generate(self, system, user):
        from .text import stem
        W = lambda t: {stem(w) for w in re.findall(r"\w+", t.lower())}
        kw = re.search(r"KEYWORDS:\s*(.*)", user)
        qt = W(kw.group(1) if kw else "")
        ctx = re.findall(r"\[(\d+)\] \((.*?)\) \S+\n(.*?)(?=\n\[\d+\] \(|\n</context>|\Z)", user, re.S)
        scored = []
        for cid, head, body in ctx:
            score = len(qt & W(head + " " + body))
            if score:
                scored.append((score, int(cid), head, body))
        if not scored:
            return "NOT_FOUND"
        scored.sort(key=lambda x: (-x[0], x[1]))
        out = []
        top = scored[0][0]
        picked_chunks = [x for x in scored[:3] if x[0] >= 0.55 * top]
        for score, cid, head, body in picked_chunks:
            lines = [re.sub(r"[|\-]{2,}", " ", l).strip(" |-") for l in re.split(r"\n+", body)]
            lines = [l for l in lines if len(l) > 3]
            best = sorted(range(len(lines)), key=lambda i: (-len(qt & W(lines[i])), i))[:3]
            idx = set()
            for i in best:
                if qt & W(lines[i]):
                    idx.add(i)
                    if lines[i].endswith(":"):                 # a list intro: keep the list items that follow it
                        idx.update(range(i + 1, min(i + 5, len(lines))))
            picked = [lines[i] for i in sorted(idx)] or lines[:2]
            out.append(f"{head.split('>')[-1].strip()}: " + "; ".join(picked) + f" [{cid}]")
        return " ".join(out)


class GeminiLLM:
    name = "gemini"

    def __init__(self):
        self.key, self.model = os.environ["GEMINI_API_KEY"], os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    def generate(self, system, user):
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                       headers={"x-goog-api-key": self.key}, timeout=20,
                       json={"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": user}]}],
                             "generationConfig": {"temperature": 0.1, "maxOutputTokens": 700}})
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]


class GroqLLM:
    name = "groq"

    def __init__(self):
        self.key, self.model = os.environ["GROQ_API_KEY"], os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    def generate(self, system, user):
        r = httpx.post("https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {self.key}"}, timeout=20,
                       json={"model": self.model, "temperature": 0.1, "max_tokens": 700,
                             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


class XaiLLM:
    """xAI Grok API (OpenAI-compatible). Set XAI_API_KEY and XAI_MODEL (check the current model name in the xAI console)."""
    name = "xai"

    def __init__(self):
        self.key, self.model = os.environ["XAI_API_KEY"], os.getenv("XAI_MODEL", "grok-3-mini")

    def generate(self, system, user):
        r = httpx.post("https://api.x.ai/v1/chat/completions", headers={"Authorization": f"Bearer {self.key}"}, timeout=30,
                       json={"model": self.model, "temperature": 0.1, "max_tokens": 700,
                             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


class OllamaLLM:
    name = "ollama"

    def __init__(self):
        self.model, self.host = os.getenv("OLLAMA_MODEL", "llama3.1:8b"), os.getenv("OLLAMA_HOST", "http://localhost:11434")

    def generate(self, system, user):
        r = httpx.post(f"{self.host}/api/chat", timeout=120, json={"model": self.model, "stream": False, "options": {"temperature": 0.1},
                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return r.json()["message"]["content"]


class BedrockLLM:
    name = "bedrock"

    def __init__(self):
        import boto3
        self.c = boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "ap-south-1"))
        self.model = os.environ["BEDROCK_MODEL_ID"]       # use the India cross-Region inference profile id

    def generate(self, system, user):
        kw = {}
        if os.getenv("BEDROCK_GUARDRAIL_ID"):
            kw["guardrailConfig"] = {"guardrailIdentifier": os.environ["BEDROCK_GUARDRAIL_ID"], "guardrailVersion": os.getenv("BEDROCK_GUARDRAIL_VERSION", "DRAFT")}
        r = self.c.converse(modelId=self.model, system=[{"text": system}], messages=[{"role": "user", "content": [{"text": user}]}],
                            inferenceConfig={"temperature": 0.1, "maxTokens": 700}, **kw)
        return r["output"]["message"]["content"][0]["text"]


log = logging.getLogger("saathi")


class Pacer:
    """Keeps estimated tokens/minute under the provider's free-tier cap by waiting (bounded), instead of failing with 429."""

    def __init__(self, tpm):
        self.tpm, self.events, self.lock = tpm, deque(), threading.Lock()

    def wait(self, tokens, max_wait):
        deadline = time.time() + max_wait
        while True:
            with self.lock:
                now = time.time()
                while self.events and now - self.events[0][0] > 60:
                    self.events.popleft()
                if not self.events or sum(t for _, t in self.events) + tokens <= self.tpm:
                    self.events.append((now, tokens))
                    return True
                sleep_for = 60 - (now - self.events[0][0]) + 0.05
            if time.time() + sleep_for > deadline:
                return False
            time.sleep(min(sleep_for, 2))


class LLMClient:
    """Circuit breaker + graceful degradation. generate() -> (text, degraded: bool)."""

    def __init__(self, primary, fallback=None, max_fails=3, cooldown=30):
        self.primary, self.fallback = primary, fallback or StubLLM()
        self.max_fails, self.cooldown, self.fails, self.open_until = max_fails, cooldown, 0, 0.0
        self.sem = threading.BoundedSemaphore(int(os.getenv("LLM_CONCURRENCY", "4")))
        self.queue_timeout = float(os.getenv("LLM_QUEUE_TIMEOUT", "6"))
        self.pacer = Pacer(int(os.getenv("LLM_TPM", "9000")))      # Groq free tier is ~12k tokens/min on the 70B model
        self.last_error = None
        self.calls = 0
        self.degraded_calls = 0
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0

    def _record(self, system, user, out, degraded):
        self.calls += 1
        if degraded:
            self.degraded_calls += 1
        else:
            self.total_prompt_tokens += max(1, (len(system) + len(user)) // 4)
            self.total_completion_tokens += max(1, len(out) // 4)
        return out, degraded

    def generate(self, system, user):
        if self.primary is None or time.time() < self.open_until:
            return self._record(system, user, self.fallback.generate(system, user), True)
        if not self.sem.acquire(timeout=self.queue_timeout):      # LLM saturated: degrade instead of making the user wait
            return self._record(system, user, self.fallback.generate(system, user), True)
        try:
            if not self.pacer.wait((len(system) + len(user)) // 3 + 400, self.queue_timeout):
                self.last_error = "paced: token budget for this minute exhausted (LLM_TPM)"
                return self._record(system, user, self.fallback.generate(system, user), True)
            rate_limited = False
            for attempt in range(2):
                try:
                    out = self.primary.generate(system, user)
                    self.fails = 0
                    self.last_error = None
                    return self._record(system, user, out, False)
                except Exception as e:
                    wait = 0.3 * (attempt + 1)
                    resp = getattr(e, "response", None)
                    body = (resp.text[:200] if resp is not None else str(e)[:200])
                    self.last_error = f"{type(e).__name__}: {getattr(resp, 'status_code', '')} {body}".strip()
                    log.warning("llm_error %s", self.last_error)
                    if resp is not None and resp.status_code == 429:      # free-tier rate limit: honour Retry-After
                        rate_limited = True
                        try:
                            wait = min(float(resp.headers.get("retry-after", "2")), 6)
                        except ValueError:
                            wait = 2
                    time.sleep(wait)
            if not rate_limited:                                   # a 429 is throttling, not an outage
                self.fails += 1
            if self.fails >= self.max_fails:
                self.open_until = time.time() + self.cooldown
            return self._record(system, user, self.fallback.generate(system, user), True)
        finally:
            self.sem.release()


def get_llm():
    p = os.getenv("LLM_PROVIDER", "stub").lower()
    table = {"gemini": GeminiLLM, "groq": GroqLLM, "xai": XaiLLM, "grok": XaiLLM, "ollama": OllamaLLM, "bedrock": BedrockLLM}
    return LLMClient(table[p]() if p in table else None)
