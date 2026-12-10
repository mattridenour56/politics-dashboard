"""Shared helpers for every fetcher: paths, polite HTTP with retries + cache, JSON output.

Rules (see CLAUDE.md): never print or store API keys; each fetcher writes its own files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "site" / "public" / "data"
CONFIG_DIR = ROOT / "config"
CACHE_DIR = ROOT / ".cache"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 politics-dashboard (+https://github.com/mattridenour56/politics-dashboard)"
)

_SECRET_PARAMS = re.compile(r"([?&](?:api_key|apikey|key)=)[^&]+", re.I)
_last_request: dict[str, float] = {}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def redact(url: str) -> str:
    """Remove API keys from a URL before it is logged or stored."""
    return _SECRET_PARAMS.sub(r"\1REDACTED", url)


def env_key(name: str) -> str | None:
    """Read an API key from the environment. Returns None if missing (never prints it)."""
    value = os.environ.get(name, "").strip()
    return value or None


def load_config(name: str) -> dict[str, Any]:
    with open(CONFIG_DIR / name, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def http_get(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    min_interval: float = 0.5,
    retries: int = 4,
    timeout: float = 60,
    cache_hours: float | None = None,
) -> requests.Response | bytes:
    """GET with per-host rate limiting, retries with backoff and an optional disk cache.

    With cache_hours set, returns the cached body (bytes) when fresh enough; otherwise a Response.
    """
    cache_path = None
    if cache_hours is not None:
        safe = {k: v for k, v in (params or {}).items() if k.lower() not in ("api_key", "apikey", "key")}
        digest = hashlib.sha256((url + json.dumps(safe, sort_keys=True)).encode()).hexdigest()[:24]
        cache_path = CACHE_DIR / "http" / digest
        if cache_path.exists() and time.time() - cache_path.stat().st_mtime < cache_hours * 3600:
            return cache_path.read_bytes()

    host = requests.utils.urlparse(url).netloc
    last_err: Exception | None = None
    for attempt in range(retries):
        wait = min_interval - (time.time() - _last_request.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        _last_request[host] = time.time()
        try:
            resp = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
            if resp.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {resp.status_code} for {redact(resp.url)}")
            resp.raise_for_status()
            if cache_path is not None:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_bytes(resp.content)
            return resp
        except requests.RequestException as e:  # includes HTTPError
            last_err = requests.RequestException(redact(str(e)))
            time.sleep(min(60, 2 ** attempt * 2))
    raise RuntimeError(f"GET failed after {retries} tries: {last_err}")


def write_json(rel_path: str, data: Any, *, compact: bool = False) -> Path:
    """Write JSON under site/public/data/. Only rewrites the file if the content changed."""
    path = DATA_DIR / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    else:
        text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False)
    text += "\n"
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
    return path


def read_json(rel_path: str, default: Any = None) -> Any:
    path = DATA_DIR / rel_path
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)
