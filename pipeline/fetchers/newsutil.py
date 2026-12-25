"""Shared news helpers (not a fetcher): links, video flags, merging and choosing stories.

The stories themselves come from GDELT's downloadable files (fetchers/gdelt_files.py).
"""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, quote_plus, urlencode, urlparse, urlunparse

GDELT_API = "https://api.gdeltproject.org/api/v2/doc/doc"

# Hosts / URL parts that mean "this link is a video".
_VIDEO_HOSTS = ("youtube.com", "youtu.be", "c-span.org", "vimeo.com", "rumble.com")
_VIDEO_URL = re.compile(r"(/videos?/|/video[-_]|//video\.|/watch[/?]|/clip/|/clips/|/live-news/)", re.I)
_VIDEO_TITLE = re.compile(r"^(watch|video)\b|\b(video|watch live)\s*[:|]|\[video\]|\(video\)", re.I)

_TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|ocid$|cmpid$|cmp$|smid$|ref$|taid$|mc_|guccounter)", re.I)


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
    host = urlparse(url).netloc.lower().split(":")[0]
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

    When two copies meet, the newest is kept with the earliest date, and their `found`
    lists are combined.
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
    if other.get("date") and (not keep.get("date") or other["date"] < keep["date"]):
        keep["date"] = other["date"]
    keep["video"] = bool(keep.get("video") or other.get("video"))
    if other.get("outlet") and (not keep.get("outlet") or keep.get("outlet") == keep.get("domain")):
        keep["outlet"] = other["outlet"]


def gdelt_search_page(query: str, days: int) -> str:
    """GDELT's own search page for the same words. A link for visitors; the pipeline never requests it."""
    params = {"query": f"{query} sourcelang:english", "mode": "ArtList", "format": "html", "timespan": f"{days}d",
              "maxrecords": "75", "sort": "DateDesc"}
    return GDELT_API + "?" + urlencode(params, quote_via=quote_plus)


def is_google_link(url: str) -> bool:
    host = domain_of(url or "")
    return host == "google.com" or host.endswith(".google.com")


def _day_by_day(group: list[dict]) -> list[dict]:
    """The newest story of each day, then the second newest of each day, and so on."""
    days: dict[str, list[dict]] = {}
    for it in group:
        days.setdefault((it.get("date") or "")[:10], []).append(it)
    order = sorted(days, reverse=True)
    out: list[dict] = []
    for turn in range(max(map(len, days.values()), default=0)):
        out.extend(days[d][turn] for d in order if turn < len(days[d]))
    return out


def pick_items(items: list[dict], last_name: str, cap: int, threshold: float) -> list[dict]:
    """At most `cap` different stories, newest first.

    When there are more, stories with the person's name in the headline come first, then the rest, and
    each day gets a turn, so one busy evening does not push out the rest of the month.
    """
    seen: dict[tuple, dict] = {}
    for it in sorted(items, key=lambda r: (r.get("date") or "", r["url"]), reverse=True):
        key = tuple(title_words(it["title"]))
        if key not in seen:
            seen[key] = dict(it)
        elif it.get("date"):                               # the same story on many sites
            seen[key]["date"] = it["date"]
    unique = list(seen.values())
    if len(unique) > cap:
        name = title_words(last_name)

        def in_headline(it: dict) -> bool:
            words = title_words(it["title"])
            return bool(name) and any(words[i:i + len(name)] == name for i in range(len(words)))
        order = _day_by_day([it for it in unique if in_headline(it)]) + \
            _day_by_day([it for it in unique if not in_headline(it)])
        unique = []
        for it in order:
            if len(unique) >= cap:
                break
            if not any(similar_titles(k["title"], it["title"], threshold) for k in unique):
                unique.append(it)
    return merge_items(unique, threshold)[:cap]
