"""News mention counts for major and candidate bills (feeds the "heavy coverage" rule).

Counted from the same GDELT files as the `news` step (fetchers/gdelt_files.py): a story counts when GDELT
found the bill's popular or short title in it (e.g. "Chip Security Act") and it also mentions members of
Congress or a U.S. place. The count is how many different headlines there were in the last `news_window_days`
(config/major_bills.yaml).

GDELT only keeps plain capitalized names whole. It cuts names with abbreviations (SAVE America Act), small
words (Right to Worship Act), numbers or commas, and it does not list bill numbers. Such bills get
`count: null` with a `note`, never a zero. If GDELT did record one whole now and then, the count is shown
as "at least" (`capped: true`).

Candidates: last night's major bills, bills with many cosponsors, and bills past "introduced" with recent
action (knobs in config/pipeline.yaml -> news). Every candidate is counted every night.

Popular / short titles come from the Congress.gov "titles" endpoint (one request per
bill, kept in this file so it is asked only once).

Writes: news/bills.json (shape in docs/DATA.md). major_bills reads it.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from common import congress_api_get, congress_on, eastern_now, load_config, load_pipeline_config, now_iso, read_json, write_json_records
from fetchers import gdelt_files
from fetchers.newsutil import gdelt_search_page, title_words

NAME = "bill_news"

# Congress.gov title types, best first, for the title people use in the news.
_TITLE_PREF = [
    re.compile(r"^Popular Title", re.I),
    re.compile(r"^Short Title\(s\) as Enacted$", re.I),
    re.compile(r"^Short Title\(s\) as Passed", re.I),
    re.compile(r"^Short Title\(s\) as Reported", re.I),
    re.compile(r"^Short Title\(s\) as Introduced", re.I),
    re.compile(r"^Short Title", re.I),
]

_API_TYPE = {"HR": "hr", "S": "s", "HJRES": "hjres", "SJRES": "sjres", "HCONRES": "hconres",
             "SCONRES": "sconres", "HRES": "hres", "SRES": "sres"}


def pick_title(titles: list[dict]) -> str | None:
    """Best popular/short title from a Congress.gov titles list, without 'of 2025'."""
    usable = [t for t in titles if "portions" not in (t.get("titleType") or "").lower()]
    for pat in _TITLE_PREF:
        for t in usable:
            if pat.search(t.get("titleType") or "") and t.get("title"):
                return clean_title(t["title"])
    return None


def clean_title(title: str) -> str:
    t = re.sub(r"\s+of\s+(19|20)\d\d\s*$", "", title.strip().rstrip("."))
    return re.sub(r"\s+", " ", t)


# A name GDELT keeps whole: capitalized words only, ending in "Act".
_WHOLE_NAME = re.compile(r"(?:[A-Z][a-z]+(?:-[A-Za-z][a-z]+)*\s+)+Act")


def countable(title: str | None) -> bool:
    return bool(title and _WHOLE_NAME.fullmatch(title))


def count_mentions(stories: list[dict], names: set[str]) -> dict[str, int]:
    """{bill name: how many different headlines}. The longest known name wins: a story about the
    "Sam Graves Water Resources Development Act" is not also one about another "... Development Act"."""
    heads: dict[str, set] = {}
    for s in stories:
        for found in s["bills"]:
            words = found.split()
            for i in range(len(words) - 1):                # GDELT may put words before a name
                name = " ".join(words[i:])
                if name in names:
                    heads.setdefault(name, set()).add(tuple(title_words(s["title"])))
                    break
    return {n: len(h) for n, h in heads.items()}


def candidates(bills: list[dict], major_ids: set[str], cfg: dict, window_days: int, exclude: list[str]) -> list[dict]:
    min_co = int(cfg.get("bill_candidate_min_cosponsors", 20))
    since = (date.today() - timedelta(days=window_days)).isoformat()
    out = []
    for b in bills:
        title = (b.get("title") or "").lower()
        if any(w.lower() in title for w in exclude):
            continue
        recent = ((b.get("latestAction") or {}).get("date") or "") >= since and b.get("stage") not in (None, "introduced")
        if b["id"] in major_ids or (b.get("cosponsorCount") or 0) >= min_co or recent:
            out.append(b)
    return out


def run() -> dict:
    warnings: list[str] = []
    cfg = load_pipeline_config().get("news") or {}
    mb_cfg = load_config("major_bills.yaml")
    window = int((mb_cfg.get("rules") or {}).get("news_window_days", 30))
    now = eastern_now()
    congress = congress_on(now)
    bills_file = read_json(f"bills/{congress}.json", default=None)
    if bills_file is None:
        raise RuntimeError(f"bills/{congress}.json is missing; run the bills step first.")
    bills = bills_file.get("bills") or []   # empty in the first days of a new Congress
    major_ids = {b["id"] for b in (read_json("major_bills.json", default=None) or {}).get("bills") or []}
    old = read_json("news/bills.json", default=None) or {}
    # Bills of an earlier Congress are dead; their counts go as soon as a new Congress begins.
    store: dict[str, dict] = {r["id"]: r for r in old.get("bills") or [] if r["id"].endswith(f"-{congress}")}

    cands = candidates(bills, major_ids, cfg, window, mb_cfg.get("floor_vote_exclude_title_keywords") or [])
    got = gdelt_files.load(gdelt_files.roster(), cfg, window)     # raises when GDELT is down: old counts stay
    warnings += got["warnings"]
    partial = got["files"] < 0.95 * got["expected"]

    # Learn the titles of new candidates, most recent action first.
    max_t = int(cfg.get("bill_max_title_requests_per_run", 300))
    titles = {i: r["searchTitle"] for i, r in store.items() if "searchTitle" in r}
    ask = [b for b in cands if b["id"] not in titles]
    ask.sort(key=lambda b: (b.get("latestAction") or {}).get("date") or "", reverse=True)
    for b in ask[:max_t]:
        api_type = _API_TYPE.get(b.get("type") or "")
        if not api_type:
            titles[b["id"]] = None
            continue
        try:
            data = congress_api_get(f"bill/{b['congress']}/{api_type}/{b['number']}/titles", {"limit": 250},
                                    cache_hours=24 * 30)
            titles[b["id"]] = pick_title(data.get("titles") or [])
        except Exception as e:  # asked again tomorrow
            warnings.append(f"{b['label']}: could not read titles ({str(e)[:120]})")

    counts = count_mentions(got["stories"], {gdelt_files.plain(t) for t in titles.values() if t})
    records = [record(b["id"], titles, counts, partial, window) for b in sorted(cands, key=lambda b: b["id"])]
    counted = sum(r["count"] is not None for r in records)
    waiting = sum("searchTitle" not in r for r in records)
    write_json_records("news/bills.json", {
        "generated": now_iso(),
        "congress": congress,
        "windowDays": window,
        "source": "GDELT Global Knowledge Graph files (https://www.gdeltproject.org/); popular/short titles from Congress.gov",
        "about": "count = different headlines of stories that name the bill in the last windowDays; capped = true means at "
                 "least that many. null = not counted, with the reason in note (it does not mean zero).",
        "state": {"candidates": len(cands), "counted": counted, "waitingForTitle": waiting,
                  "filesRead": got["files"], "filesExpected": got["expected"]},
    }, "bills", records)
    if waiting:
        warnings.append(f"{waiting} candidate bills still waiting for their news name (budget {max_t} lookups per night).")
    print(f"    {len(cands)} candidates, {counted} counted, {waiting} waiting for a title", flush=True)
    return {"items": counted, "warnings": warnings}


def record(bill_id: str, titles: dict[str, str | None], counts: dict[str, int], partial: bool, window: int) -> dict:
    """One row of news/bills.json. partial = some of the window's files could not be read."""
    if bill_id not in titles:
        return {"id": bill_id, "count": None, "note": "Its news name has not been looked up yet."}
    title = titles[bill_id]
    n = counts.get(gdelt_files.plain(title), 0) if title else 0
    whole = countable(title)
    note = None
    if not title:
        note = "This bill has no short name to look for."
    elif not n and not whole:
        note = "GDELT does not record this name whole, so it can't be counted."
    elif not n and partial:
        note = "Not all of GDELT's files could be read, so zero is not certain."
    rec = {"id": bill_id, "searchTitle": title, "count": None if note else n,
           "capped": bool(n and (partial or not whole)), "checked": date.today().isoformat(), "via": "gdelt-files",
           "source": gdelt_search_page(f'"{title}"', window) if title else None}
    if note:
        rec["note"] = note
    return rec
