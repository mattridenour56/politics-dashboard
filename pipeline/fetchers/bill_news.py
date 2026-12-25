"""News mention counts for major and candidate bills (feeds the "heavy coverage" rule).

For each candidate bill, search GDELT (or Google News RSS when GDELT refuses; `via` says which)
(English articles, last `news_window_days` from
config/major_bills.yaml) for the bill's popular or short title, e.g. "One Big Beautiful
Bill Act", or its number when it has no short title. The count is how many distinct
articles came back (GDELT returns at most `bill_max_records`; a count at the cap means
"at least that many").

Candidates: last night's major bills, bills with many cosponsors, and bills past
"introduced" with recent action (knobs in config/pipeline.yaml -> news). A count is
re-done after `bill_recount_days`; each night does at most `bill_max_queries_per_run`
searches, oldest first, so every candidate is refreshed within a few nights.

Popular / short titles come from the Congress.gov "titles" endpoint (one request per
bill, kept in this file so it is asked only once).

Writes: news/bills.json (shape in docs/DATA.md). major_bills reads it.
"""
from __future__ import annotations

import re
import time
from datetime import date, timedelta

from common import congress_api_get, congress_on, eastern_now, load_config, load_pipeline_config, now_iso, read_json, write_json_records
from fetchers.newsutil import (SourceError, gdelt_query_url, gdelt_search, google_search, google_search_url,
                               merge_items)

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


def bill_query(label: str, title: str | None) -> str:
    """Search phrase (without source-specific operators): popular/short title OR the bill number."""
    if title and len(title.split()) >= 2:
        return f'("{title}" OR "{label}")'
    return f'"{label}"'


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
    cand_ids = {b["id"] for b in cands}
    recount = (date.today() - timedelta(days=int(cfg.get("bill_recount_days", 7)))).isoformat()
    due = [b for b in cands if (store.get(b["id"]) or {}).get("checked", "") < recount]
    # Never-counted first, then oldest count, then most recent action.
    due.sort(key=lambda b: ((store.get(b["id"]) or {}).get("checked") or "",
                            -int(((b.get("latestAction") or {}).get("date") or "0000-00-00").replace("-", ""))))
    max_q = int(cfg.get("bill_max_queries_per_run", 150))
    max_t = int(cfg.get("bill_max_title_requests_per_run", 300))
    cap = int(cfg.get("bill_max_records", 250))
    gap = float(cfg.get("gdelt_min_interval_seconds", 5.5))
    gap_n = float(cfg.get("google_min_interval_seconds", 3.0))
    google_cap = int(cfg.get("google_max_records", 100))
    fallbacks = 0
    sim = float(cfg.get("duplicate_title_similarity", 0.8))
    title_reqs = queries = fails = 0
    first_error = None
    started = time.time()

    for b in due:
        if queries >= max_q:
            break
        rec = dict(store.get(b["id"]) or {})
        if "searchTitle" not in rec:
            if title_reqs >= max_t:
                continue
            api_type = _API_TYPE.get(b.get("type") or "")
            if api_type:
                try:
                    data = congress_api_get(f"bill/{b['congress']}/{api_type}/{b['number']}/titles", {"limit": 250},
                                            cache_hours=24 * 30)
                    rec["searchTitle"] = pick_title(data.get("titles") or [])
                except Exception as e:  # titles are a nice-to-have; fall back to the number
                    warnings.append(f"{b['label']}: could not read titles ({str(e)[:120]})")
                    rec["searchTitle"] = None
                title_reqs += 1
            else:
                rec["searchTitle"] = None
        q = bill_query(b["label"], rec.get("searchTitle"))
        queries += 1
        today_s = date.today().isoformat()
        try:
            try:
                gq = q + " sourcelang:english"
                arts = merge_items(gdelt_search(gq, window, cap, gap), sim)
                rec.update(count=len(arts), capped=len(arts) >= cap, checked=today_s, via="gdelt",
                           query=gq, source=gdelt_query_url(gq, window, cap, fmt="html"), error=None)
            except (SourceError, RuntimeError) as e:
                # Fallback: Google News RSS (returns at most ~100 stories, so 100 = "100+").
                first_error = first_error or str(e)[:200]
                arts = merge_items(google_search(q, window, gap_n), sim)
                rec.update(count=len(arts), capped=len(arts) >= google_cap, checked=today_s, via="google",
                           query=q, source=google_search_url(f"{q} when:{window}d"), error=None)
                fallbacks += 1
        except (SourceError, RuntimeError) as e:
            fails += 1
            first_error = first_error or str(e)[:200]
            rec.update(error=str(e)[:200], query=q)
            if fails >= 5 and fails == queries:
                warnings.append("Both news sources failed for the first 5 bills; stopped for tonight.")
                store[b["id"]] = rec
                break
        store[b["id"]] = rec

    # Drop bills that are no longer candidates and whose count is older than the window.
    too_old = (date.today() - timedelta(days=window)).isoformat()
    store = {k: v for k, v in store.items() if k in cand_ids or (v.get("checked") or "") >= too_old}
    write_json_records("news/bills.json", {
        "generated": now_iso(),
        "congress": congress,
        "windowDays": window,
        "source": "GDELT DOC 2.0 API (English articles), Google News RSS when GDELT is unavailable (via = which); "
                  "popular/short titles from Congress.gov",
        "about": "count = distinct articles mentioning the bill's popular/short title (or number) in the last windowDays; "
                 "capped = true means at least that many (GDELT returns up to bill_max_records, Google News about 100). "
                 "null/absent = not counted yet.",
        "state": {"candidates": len(cands), "dueTonight": len(due), "searched": queries, "googleFallbacks": fallbacks,
                  "titleRequests": title_reqs,
                  "minutes": round((time.time() - started) / 60, 1)},
    }, "bills", [{"id": k, **{kk: vv for kk, vv in v.items() if kk != "id"}} for k, v in sorted(store.items())])
    if fallbacks:
        warnings.append(f"GDELT unavailable for {fallbacks} of {queries} bills, counted with Google News instead "
                        f"(first GDELT error: {first_error})")
    if fails:
        warnings.append(f"{fails} of {queries} bill searches failed on both sources; first error: {first_error}")
    left = max(0, len(due) - queries)
    if left:
        warnings.append(f"{left} candidate bills still waiting for a news count (budget {max_q} per night).")
    print(f"    {len(cands)} candidates, {queries} searched, {fails} failed, {title_reqs} title requests", flush=True)
    if queries and fails == queries:
        raise RuntimeError(f"Every bill news search failed: {first_error}")
    return {"items": sum(1 for v in store.values() if v.get("count") is not None), "warnings": warnings}
