"""Shared news helpers (not a fetcher): GDELT and Google News searches, merging and de-duplication.

Used by the `news` (people) and `bill_news` (bill counts) fetchers.
Both sources are free and need no key:
  - GDELT DOC 2.0 API  https://api.gdeltproject.org/api/v2/doc/doc  (asks for ~1 request / 5 s)
  - Google News RSS    https://news.google.com/rss/search?q=...
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, quote_plus, urlencode, urlparse, urlunparse

from common import http_get

GDELT_API = "https://api.gdeltproject.org/api/v2/doc/doc"
GOOGLE_RSS = "https://news.google.com/rss/search"

# Hosts / URL parts that mean "this link is a video".
_VIDEO_HOSTS = ("youtube.com", "youtu.be", "c-span.org", "vimeo.com", "rumble.com")
_VIDEO_URL = re.compile(r"(/videos?/|/video[-_]|//video\.|/watch[/?]|/clip/|/clips/|/live-news/)", re.I)
_VIDEO_TITLE = re.compile(r"^(watch|video)\b|\b(video|watch live)\s*[:|]|\[video\]|\(video\)", re.I)

_TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|ocid$|cmpid$|cmp$|smid$|ref$|taid$|mc_|guccounter)", re.I)


class SourceError(RuntimeError):
    """A news source answered, but not with usable results (e.g. a GDELT error message)."""


# GDELT refuses some shared machines (HTTP 429), always or now and then. A refused request is
# not retried (Google News covers it); GDELT is dropped for the rest of the run after
# GDELT_GIVE_UP_AFTER refusals in a row, or when more than half of at least
# GDELT_RATIO_MIN_TRIES requests failed.
GDELT_GIVE_UP_AFTER = 4
GDELT_RATIO_MIN_TRIES = 20
_gdelt = {"ok": 0, "fail": 0, "fail_streak": 0}


def gdelt_available() -> bool:
    if _gdelt["fail_streak"] >= GDELT_GIVE_UP_AFTER:
        return False
    tries = _gdelt["ok"] + _gdelt["fail"]
    return not (tries >= GDELT_RATIO_MIN_TRIES and _gdelt["fail"] > _gdelt["ok"])


def canonical_url(url: str) -> str:
    """Lowercase host, no www., no tracking parameters, no fragment, no trailing slash."""
    try:
        u = urlparse(url.strip())
    except ValueError:
        return url
    host = u.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("amp.") or host.startswith("m."):
        host = host.split(".", 1)[1]
    q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=False) if not _TRACKING.match(k)]
    path = re.sub(r"/(amp/?)?$", "", u.path) or "/"
    return urlunparse(("https", host, path, "", urlencode(q), ""))


def domain_of(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def is_video(url: str, title: str = "", outlet_url: str = "") -> bool:
    for u in (url, outlet_url):
        if not u:
            continue
        host = domain_of(u)
        if any(host == h or host.endswith("." + h) for h in _VIDEO_HOSTS):
            return True
    if url and _VIDEO_URL.search(url):
        return True
    return bool(_VIDEO_TITLE.search(title or ""))


_WORD = re.compile(r"[a-z0-9]+")


def title_words(title: str) -> list[str]:
    return _WORD.findall((title or "").lower())


def similar_titles(a: str, b: str, threshold: float) -> bool:
    """Near-identical headlines: same words, or one a cut-off copy of the other, or high word overlap."""
    wa, wb = title_words(a), title_words(b)
    if not wa or not wb:
        return False
    if wa == wb:
        return True
    short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    if len(short) >= 5 and long_[: len(short)] == short:
        return True
    sa, sb = set(wa), set(wb)
    return len(sa & sb) / len(sa | sb) >= threshold


def merge_items(items: list[dict], threshold: float) -> list[dict]:
    """De-duplicate by URL, then by near-identical title. Newest first.

    When two copies meet, the one with a direct article link (not a news.google.com
    redirect) is kept, the earliest date wins, and their `found` lists are combined.
    """
    out: list[dict] = []
    by_url: dict[str, dict] = {}
    for it in items:
        if (it.get("outlet") or "").startswith("http"):
            it["outlet"] = domain_of(it["outlet"]).rstrip("/") or None
    for it in sorted(items, key=lambda r: r.get("date") or "", reverse=True):
        key = canonical_url(it["url"])
        twin = by_url.get(key)
        if twin is None:
            twin = next((o for o in out if similar_titles(o["title"], it["title"], threshold)), None)
        if twin is None:
            new = dict(it)
            new["found"] = sorted(set(it.get("found") or []))
            out.append(new)
            by_url[key] = new
            continue
        _absorb(twin, it)
        by_url[key] = twin
    out.sort(key=lambda r: (r.get("date") or "", r["url"]), reverse=True)
    return out


def _absorb(keep: dict, other: dict) -> None:
    keep["found"] = sorted(set(keep.get("found") or []) | set(other.get("found") or []))
    if "news.google.com" in keep["url"] and "news.google.com" not in other["url"]:
        for k in ("url", "domain"):
            keep[k] = other[k]
        if not keep.get("outlet"):
            keep["outlet"] = other.get("outlet")
    if other.get("date") and (not keep.get("date") or other["date"] < keep["date"]):
        keep["date"] = other["date"]
    keep["video"] = bool(keep.get("video") or other.get("video"))
    if other.get("outlet") and (not keep.get("outlet") or keep.get("outlet") == keep.get("domain")):
        keep["outlet"] = other["outlet"]


# ---------------------------------------------------------------- GDELT

def gdelt_query_url(query: str, days: int, max_records: int, fmt: str = "json") -> str:
    """Full GDELT DOC API URL (no key involved) — also used as a human 'source' link with fmt=html."""
    params = {"query": query, "mode": "ArtList", "format": fmt, "timespan": f"{days}d",
              "maxrecords": str(max_records), "sort": "DateDesc"}
    return GDELT_API + "?" + urlencode(params, quote_via=quote_plus)


def gdelt_search(query: str, days: int, max_records: int, min_interval: float) -> list[dict]:
    """GDELT ArtList search. Returns items in our shape; raises SourceError on a GDELT error message."""
    if not gdelt_available():
        raise SourceError("GDELT: skipped for the rest of this run after repeated refusals")
    url = gdelt_query_url(query, days, max_records)
    try:
        resp = http_get(url, min_interval=min_interval, timeout=60, retries=1)
    except RuntimeError:
        _gdelt["fail_streak"] += 1
        _gdelt["fail"] += 1
        raise
    _gdelt["fail_streak"] = 0
    _gdelt["ok"] += 1
    body = resp if isinstance(resp, bytes) else resp.content
    text = body.decode("utf-8", "replace").strip()
    if not text or text == "{}":
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # GDELT answers errors as plain text with HTTP 200 (e.g. "phrase too short").
        raise SourceError("GDELT: " + text[:160].replace("\n", " "))
    out = []
    for a in data.get("articles") or []:
        url_ = a.get("url")
        title = (a.get("title") or "").strip()
        if not url_ or not title:
            continue
        if a.get("language") and a["language"].lower() not in ("english", "eng"):
            continue
        out.append({
            "url": url_, "title": title, "outlet": None, "domain": a.get("domain") or domain_of(url_),
            "date": _gdelt_date(a.get("seendate")), "video": is_video(url_, title), "found": ["gdelt"],
        })
    return out


def _gdelt_date(s: str | None) -> str | None:
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


# ---------------------------------------------------------------- Google News RSS

def google_rss_url(query: str, days: int) -> str:
    params = {"q": f"{query} when:{days}d", "hl": "en-US", "gl": "US", "ceid": "US:en"}
    return GOOGLE_RSS + "?" + urlencode(params, quote_via=quote_plus)


def google_search_url(query: str) -> str:
    """Human-facing Google News search page for the same query (a 'source' link)."""
    return "https://news.google.com/search?" + urlencode({"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"}, quote_via=quote_plus)


def google_search(query: str, days: int, min_interval: float) -> list[dict]:
    resp = http_get(google_rss_url(query, days), min_interval=min_interval, timeout=60, retries=3)
    body = resp if isinstance(resp, bytes) else resp.content
    return parse_google_rss(body)


def parse_google_rss(body: bytes) -> list[dict]:
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise SourceError(f"Google News: could not read the feed ({e})")
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        src = item.find("source")
        outlet = (src.text or "").strip() if src is not None and src.text else None
        outlet_url = src.get("url") if src is not None else None
        if outlet and title.endswith(" - " + outlet):
            title = title[: -len(" - " + outlet)].strip()
        if not title or not link:
            continue
        date = None
        if item.findtext("pubDate"):
            try:
                date = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except (TypeError, ValueError):
                date = None
        out.append({
            "url": link, "title": title, "outlet": outlet,
            "domain": domain_of(outlet_url) if outlet_url else domain_of(link),
            "date": date, "video": is_video(link, title, outlet_url or ""), "found": ["google"],
        })
    return out
