"""Teacher-model client used to synthesise training data.

The student model (Qwen3.5 + LoRA) is trained on data produced by a stronger
teacher. Any OpenAI-compatible endpoint works: OpenRouter, DeepSeek, Groq,
Together, a local vLLM server, or Ollama's ``/v1`` bridge.

Design points
-------------
* **Stdlib only.** ``urllib`` keeps the Colab install light and avoids version
  conflicts with the training stack.
* **Resumable.** Every response is cached on disk keyed by
  ``sha256(model + messages + params)``. Re-running a notebook after a crash
  costs nothing and never duplicates work.
* **Bounded concurrency.** A small thread pool with a token-bucket limiter
  keeps free-tier rate limits happy.
* **JSON mode with repair.** Teachers sometimes wrap JSON in prose or fences;
  ``json_chat`` extracts and validates, and retries once with a stricter
  instruction before giving up.

Environment variables (first match wins)
----------------------------------------
MEDAI_TEACHER_MODEL / MEDAI_TEACHER_BASE_URL / MEDAI_TEACHER_API_KEY
OPENAI_API_KEY, OPENROUTER_API_KEY, DEEPSEEK_API_KEY, GROQ_API_KEY
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

DEFAULT_BASE_URLS = {
    "openrouter": "https://openrouter.ai/api/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "together": "https://api.together.xyz/v1",
    "openai": "https://api.openai.com/v1",
    "ollama": "http://localhost:11434/v1",
}


class TeacherError(RuntimeError):
    """Raised when the teacher endpoint cannot produce a usable answer."""


# ---------------------------------------------------------------------------
# Disk cache
# ---------------------------------------------------------------------------
class ResponseCache:
    """Content-addressed JSON cache: one file per request."""

    def __init__(self, directory: Path | str):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(model: str, messages: list[dict], params: dict) -> str:
        blob = json.dumps({"m": model, "msgs": messages, "p": params},
                          ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]

    def _path(self, key: str) -> Path:
        return self.dir / key[:2] / f"{key}.json"

    def get(self, key: str) -> Any | None:
        p = self._path(key)
        if not p.exists():
            with self._lock:
                self.misses += 1
            return None
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            with self._lock:
                self.hits += 1
            return data.get("value")
        except (json.JSONDecodeError, OSError):
            return None

    def put(self, key: str, value: Any, meta: dict | None = None) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"value": value, "meta": meta or {}, "ts": time.time()},
                      f, ensure_ascii=False)
        os.replace(tmp, p)

    def stats(self) -> dict:
        return {"hits": self.hits, "misses": self.misses,
                "hit_rate": round(self.hits / max(1, self.hits + self.misses), 3)}


# ---------------------------------------------------------------------------
# Simple token-bucket limiter
# ---------------------------------------------------------------------------
class RateLimiter:
    def __init__(self, requests_per_minute: int = 60):
        self.interval = 60.0 / max(1, requests_per_minute)
        self._next = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next:
                time.sleep(self._next - now)
                now = time.monotonic()
            self._next = now + self.interval


# ---------------------------------------------------------------------------
# Teacher client
# ---------------------------------------------------------------------------
@dataclass
class TeacherConfig:
    model: str
    base_url: str
    api_key: str
    temperature: float = 0.85
    max_tokens: int = 2048
    timeout: int = 180
    retries: int = 3
    requests_per_minute: int = 60


def _env(*names: str) -> str:
    for n in names:
        v = os.environ.get(n, "").strip()
        if v:
            return v
    return ""


def resolve_config(model: str | None = None, base_url: str | None = None,
                   api_key: str | None = None, **kwargs) -> TeacherConfig:
    """Resolve endpoint settings from arguments, then environment."""
    api_key = api_key or _env("MEDAI_TEACHER_API_KEY", "OPENROUTER_API_KEY",
                              "DEEPSEEK_API_KEY", "GROQ_API_KEY",
                              "TOGETHER_API_KEY", "OPENAI_API_KEY")
    model = model or _env("MEDAI_TEACHER_MODEL")
    if not model:
        # sensible free/cheap defaults per provider
        if _env("OPENROUTER_API_KEY"):
            model = "google/gemini-2.5-flash"
        elif _env("DEEPSEEK_API_KEY"):
            model = "deepseek-chat"
        elif _env("GROQ_API_KEY"):
            model = "llama-3.3-70b-versatile"
        else:
            model = "gpt-4o-mini"

    base_url = base_url or _env("MEDAI_TEACHER_BASE_URL")
    if not base_url:
        key_name = ("openrouter" if _env("OPENROUTER_API_KEY") else
                    "deepseek" if _env("DEEPSEEK_API_KEY") else
                    "groq" if _env("GROQ_API_KEY") else
                    "together" if _env("TOGETHER_API_KEY") else "openai")
        base_url = DEFAULT_BASE_URLS[key_name]
    base_url = base_url.rstrip("/")
    if not base_url.endswith("/v1") and "openrouter" not in base_url:
        base_url = base_url + "/v1"

    return TeacherConfig(model=model, base_url=base_url, api_key=api_key, **kwargs)


class Teacher:
    """OpenAI-compatible chat client with cache, retries and rate limiting."""

    def __init__(self, config: TeacherConfig | None = None, cache_dir: Path | str | None = None,
                 model: str | None = None, base_url: str | None = None,
                 api_key: str | None = None, **kwargs):
        self.cfg = config or resolve_config(model=model, base_url=base_url,
                                            api_key=api_key, **kwargs)
        self.cache = ResponseCache(cache_dir) if cache_dir else None
        self.limiter = RateLimiter(self.cfg.requests_per_minute)
        self.calls = 0
        self.cached_calls = 0

    # -- introspection ------------------------------------------------------
    @property
    def model(self) -> str:
        return self.cfg.model

    def available(self) -> bool:
        return bool(self.cfg.api_key) or "localhost" in self.cfg.base_url or "127.0.0.1" in self.cfg.base_url

    def describe(self) -> str:
        return f"{self.cfg.model} @ {self.cfg.base_url} (cache={'on' if self.cache else 'off'})"

    # -- HTTP ---------------------------------------------------------------
    def _post(self, payload: dict) -> dict:
        url = f"{self.cfg.base_url}/chat/completions"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.cfg.api_key:
            headers["Authorization"] = f"Bearer {self.cfg.api_key}"
        if "openrouter" in self.cfg.base_url:
            headers["HTTP-Referer"] = "https://github.com/medai"
            headers["X-Title"] = "MedAi"

        last_err: Exception | None = None
        for attempt in range(self.cfg.retries):
            try:
                self.limiter.wait()
                req = urllib.request.Request(url, data=body, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=self.cfg.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:500]
                last_err = TeacherError(f"HTTP {e.code}: {detail}")
                if e.code in (400, 401, 403, 404):
                    raise last_err from None          # not transient
                time.sleep(min(30, 2 ** attempt + random.random()))
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                last_err = TeacherError(f"{type(e).__name__}: {e}")
                time.sleep(min(30, 2 ** attempt + random.random()))
        raise last_err or TeacherError("unknown transport error")

    # -- public API ---------------------------------------------------------
    def chat(self, messages: list[dict], temperature: float | None = None,
             max_tokens: int | None = None, stop: Sequence[str] | None = None,
             use_cache: bool = True) -> str:
        params = {
            "temperature": self.cfg.temperature if temperature is None else temperature,
            "max_tokens": self.cfg.max_tokens if max_tokens is None else max_tokens,
        }
        if stop:
            params["stop"] = list(stop)

        key = ResponseCache.key(self.cfg.model, messages, params) if self.cache else ""
        if self.cache and use_cache:
            hit = self.cache.get(key)
            if hit is not None:
                self.cached_calls += 1
                return hit

        payload = {"model": self.cfg.model, "messages": messages, **params}
        data = self._post(payload)
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise TeacherError(f"Unexpected response shape: {str(data)[:400]}") from None
        text = (text or "").strip()
        if not text:
            raise TeacherError("Empty completion")
        self.calls += 1
        if self.cache:
            self.cache.put(key, text, meta={"model": self.cfg.model})
        return text

    def json_chat(self, messages: list[dict], temperature: float | None = 0.4,
                  max_tokens: int | None = None, required_keys: Sequence[str] = ()) -> dict:
        """Ask for a JSON object, tolerate fences/prose, validate, retry once."""
        strict = messages + [{
            "role": "user",
            "content": "Return ONLY a single valid JSON object. No markdown fences, no commentary.",
        }]
        last_text = ""
        for attempt in range(2):
            text = self.chat(strict if attempt else messages,
                             temperature=0.2 if attempt else temperature,
                             max_tokens=max_tokens, use_cache=(attempt == 0))
            last_text = text
            obj = extract_json(text)
            if obj is not None and all(k in obj for k in required_keys):
                return obj
        raise TeacherError(f"Could not parse JSON after retry. Tail: {last_text[-300:]!r}")

    # -- batching -----------------------------------------------------------
    def map(self, prompts: Iterable[list[dict]], fn: Callable[[str, int], Any] | None = None,
            workers: int = 4, max_items: int | None = None,
            progress: bool = True) -> list[Any]:
        """Run ``chat`` over many message lists with bounded threads.

        ``fn`` (optional) post-processes each raw reply and receives the index.
        Exceptions are returned as ``TeacherError`` objects so one bad item does
        not abort a long batch.
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        items = list(prompts)
        if max_items:
            items = items[:max_items]
        results: list[Any] = [None] * len(items)

        def work(i: int, msgs: list[dict]):
            try:
                raw = self.chat(msgs)
                return fn(raw, i) if fn else raw
            except Exception as e:                    # noqa: BLE001 - batch resilience
                return e

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(work, i, m): i for i, m in enumerate(items)}
            done = 0
            for fut in as_completed(futures):
                i = futures[fut]
                results[i] = fut.result()
                done += 1
                if progress and (done % 10 == 0 or done == len(items)):
                    ok = sum(1 for r in results if r is not None and not isinstance(r, Exception))
                    print(f"  teacher: {done}/{len(items)} done, {ok} ok", flush=True)
        return results


# ---------------------------------------------------------------------------
# JSON helpers
# ---------------------------------------------------------------------------
_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str) -> dict | None:
    """Best-effort extraction of the first JSON object in a string."""
    if not text:
        return None
    candidates: list[str] = []
    m = _FENCE.search(text)
    if m:
        candidates.append(m.group(1).strip())
    candidates.append(text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])

    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None


def parse_jsonl_text(text: str) -> list[dict]:
    """Parse one-object-per-line output, tolerating fences and blank lines."""
    out: list[dict] = []
    for line in text.splitlines():
        line = line.strip().rstrip(",")
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                out.append(obj)
        except json.JSONDecodeError:
            continue
    return out


# ---------------------------------------------------------------------------
# Small utilities used by the notebooks
# ---------------------------------------------------------------------------
def chunked(seq: Sequence, size: int) -> list[Sequence]:
    return [seq[i:i + size] for i in range(0, len(seq), size)]


def dedupe_dicts(rows: Iterable[dict], key_fields: Sequence[str]) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        key = tuple(str(r.get(k, ""))[:200] for k in key_fields)
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def write_jsonl(rows: Iterable[dict], path: Path | str) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def append_jsonl(row: dict, path: Path | str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
