"""Shared helpers for every fetcher: paths, polite HTTP with retries + cache, JSON output.

Rules (see CLAUDE.md): never print or store API keys; each fetcher writes its own files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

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
    params: dict[str, Any] | list[tuple[str, Any]] | None = None,
    min_interval: float = 0.5,
    retries: int = 4,
    timeout: float = 60,
    cache_hours: float | None = None,
    headers: dict[str, str] | None = None,
    allow_status: tuple[int, ...] = (),
    usable: Callable[[bytes], bool] | None = None,
) -> requests.Response | bytes:
    """GET with per-host rate limiting, retries with backoff and an optional disk cache.

    With cache_hours set, returns the cached body (bytes) when fresh enough; otherwise a Response.
    Status codes in allow_status (e.g. 404 when probing for a file) are returned as-is,
    without retrying and without caching.
    `usable` guards the cache against sites that answer 200 with a "not available" page: a body
    it rejects is never saved, and a saved one it rejects is asked for again.
    """
    cache_path = None
    if cache_hours is not None:
        secret = ("api_key", "apikey", "key")
        if isinstance(params, list):  # repeated parameters, e.g. the Federal Register's fields[]
            safe: Any = [[k, v] for k, v in params if k.lower() not in secret]
        else:
            safe = {k: v for k, v in (params or {}).items() if k.lower() not in secret}
        digest = hashlib.sha256((url + json.dumps(safe, sort_keys=True)).encode()).hexdigest()[:24]
        cache_path = CACHE_DIR / "http" / digest
        if cache_path.exists() and time.time() - cache_path.stat().st_mtime < cache_hours * 3600:
            saved = cache_path.read_bytes()
            if usable is None or usable(saved):
                return saved

    host = requests.utils.urlparse(url).netloc
    last_err: Exception | None = None
    for attempt in range(retries):
        wait = min_interval - (time.time() - _last_request.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        _last_request[host] = time.time()
        try:
            resp = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT, **(headers or {})})
            if resp.status_code in allow_status:
                return resp
            if resp.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {resp.status_code} for {redact(resp.url)}")
            resp.raise_for_status()
            if cache_path is not None and (usable is None or usable(resp.content)):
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


def write_json_records(rel_path: str, head: dict[str, Any], key: str, records: list[Any]) -> Path:
    """Write a big JSON object whose `key` holds a list, one record per line.

    Still valid JSON, but git diffs stay small when only a few records change.
    """
    path = DATA_DIR / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    dump = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))  # noqa: E731
    parts = [f"{dump(k)}:{dump(v)}" for k, v in head.items() if k != key]
    body = ",\n".join(dump(r) for r in records)
    text = "{" + ",".join(parts) + ("," if parts else "") + f"{dump(key)}:[\n{body}\n]}}\n"
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
    return path


def load_pipeline_config() -> dict[str, Any]:
    """Operational limits (request budgets, rates) from config/pipeline.yaml."""
    return load_config("pipeline.yaml")


def eastern_now() -> datetime:
    """Current time in Washington, DC (Congress keeps Eastern time)."""
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/New_York"))


def congress_for(year: int, month: int = 6, day: int = 15) -> int:
    """Which Congress sits on a date. A new Congress starts on January 3 of odd years."""
    if year % 2 == 1 and month == 1 and day < 3:
        year -= 1
    return (year - 1789) // 2 + 1


def congress_years(congress: int) -> list[int]:
    """The two calendar years (= sessions 1 and 2) of a Congress."""
    first = 1789 + (congress - 1) * 2
    return [first, first + 1]


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def congress_start(congress: int) -> date:
    """The day a Congress begins (January 3; set by the 20th Amendment)."""
    return date(congress_years(congress)[0], 1, 3)


def congress_on(day: date | datetime | str) -> int:
    """congress_for() for a date, a datetime or a YYYY-MM-DD string."""
    if isinstance(day, str):
        day = date.fromisoformat(day[:10])
    return congress_for(day.year, day.month, day.day)


def wrap_up_congress(now: datetime) -> int | None:
    """The Congress that just ended, while its last votes, laws and bill details are still coming in.

    None once `congress_change.finish_previous_days` (config/pipeline.yaml) have passed.
    """
    days = int((load_pipeline_config().get("congress_change") or {}).get("finish_previous_days", 60))
    current = congress_on(now)
    return current - 1 if (now.date() - congress_start(current)).days < days else None


def congress_api_get(path: str, params: dict[str, Any] | None = None, *, cache_hours: float | None = None,
                     allow_status: tuple[int, ...] = ()) -> Any:
    """GET from the Congress.gov API and return parsed JSON (or the Response for allowed statuses).

    The key travels in the X-Api-Key header, never in the URL, so it cannot leak into logs or
    stored URLs. Rate limited by config/pipeline.yaml (the API allows 5,000 requests/hour).
    """
    key = env_key("CONGRESS_API_KEY")
    if not key:
        raise RuntimeError("CONGRESS_API_KEY is not set")
    cfg = load_pipeline_config().get("congress_api", {})
    url = path if path.startswith("http") else "https://api.congress.gov/v3/" + path.lstrip("/")
    p = {"format": "json", **(params or {})}
    resp = http_get(url, params=p, headers={"X-Api-Key": key}, min_interval=float(cfg.get("min_interval_seconds", 0.8)),
                    cache_hours=cache_hours, allow_status=allow_status)
    _count_api_request()
    if isinstance(resp, bytes):
        return json.loads(resp)
    if resp.status_code in allow_status:
        return resp
    return resp.json()


_api_requests = 0


def _count_api_request() -> None:
    global _api_requests
    _api_requests += 1


def api_requests_made() -> int:
    """Congress.gov requests made by this process so far (cache hits included; close enough)."""
    return _api_requests


def strip_api_url(url: str | None) -> str | None:
    """Turn an api.congress.gov URL into a clean one with no key or format params."""
    if not url:
        return url
    return redact(url).split("?")[0]
