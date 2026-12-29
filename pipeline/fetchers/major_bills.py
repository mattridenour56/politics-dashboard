"""Major legislation: bills that meet any rule in config/major_bills.yaml.

Reads (no downloads): bills/{congress}.json, votes/{chamber}-{congress}.json and news/bills.json.
A bill is major if ANY rule is true:
  - it got a recorded roll-call vote in either chamber (any_floor_vote), unless its title
    matches floor_vote_exclude_title_keywords (procedural "rule" resolutions)
  - it has at least min_cosponsors cosponsors, unless its title matches exclude_title_keywords
  - it has at least min_news_mentions news mentions in news_window_days
    (counts from news/bills.json, written by the bill_news step; a count older than
    news_window_days, or a bill not counted yet, is null and never meets the rule)
  - it became law (became_law)

Writes: major_bills.json (shape in docs/DATA.md).
"""
from __future__ import annotations

from datetime import date, timedelta

from common import congress_on, eastern_now, load_config, now_iso, read_json, write_json

NAME = "major_bills"
CONFIG_URL = "https://github.com/mattridenour56/politics-dashboard/blob/main/config/major_bills.yaml"


def _has(title: str | None, words: list[str]) -> bool:
    t = (title or "").lower()
    return any(w.lower() in t for w in words or [])


def reasons_for(bill: dict, cfg: dict, news_mentions: int | None = None) -> list[str]:
    rules = cfg.get("rules", {})
    out = []
    title = bill.get("title")
    if rules.get("any_floor_vote") and bill.get("floorVotes") and not _has(title, cfg.get("floor_vote_exclude_title_keywords")):
        out.append("floor_vote")
    mc = rules.get("min_cosponsors")
    if mc is not None and (bill.get("cosponsorCount") or 0) >= int(mc) and not _has(title, cfg.get("exclude_title_keywords")):
        out.append("cosponsors")
    mn = rules.get("min_news_mentions")
    if mn is not None and news_mentions is not None and news_mentions >= int(mn):
        out.append("news")
    if rules.get("became_law") and bill.get("stage") == "became_law":
        out.append("became_law")
    return out


def run() -> dict:
    warnings: list[str] = []
    cfg = load_config("major_bills.yaml")
    now = eastern_now()
    congress = congress_on(now)
    bills_file = read_json(f"bills/{congress}.json", default=None)
    if bills_file is None:
        raise RuntimeError(f"bills/{congress}.json is missing; run the bills step first.")
    bills = bills_file.get("bills") or []   # empty in the first days of a new Congress
    votes = {}
    for ch in ("house", "senate"):
        for v in (read_json(f"votes/{ch}-{congress}.json", default=None) or {}).get("votes") or []:
            votes[v["id"]] = {"id": v["id"], "chamber": ch, "date": v["date"], "question": v.get("question"),
                              "result": v.get("result"), "source": v.get("source")}
    window = int((cfg.get("rules") or {}).get("news_window_days", 30))
    fresh_since = (date.today() - timedelta(days=window)).isoformat()
    news_file = read_json("news/bills.json", default=None) or {}
    news_counts = {r["id"]: r for r in news_file.get("bills") or []
                   if r.get("count") is not None and (r.get("checked") or "") >= fresh_since}
    if not news_file:
        warnings.append("news/bills.json not found yet; no bill is major from news coverage this run.")
    out = []
    for b in bills:
        nc = news_counts.get(b["id"])
        news = nc["count"] if nc else None
        reasons = reasons_for(b, cfg, news)
        if not reasons:
            continue
        out.append({
            "id": b["id"], "label": b["label"], "title": b.get("title"), "url": b["url"],
            "reasons": reasons,
            "stage": b.get("stage"), "policyArea": b.get("policyArea"), "introduced": b.get("introduced"),
            "latestAction": b.get("latestAction"),
            "sponsor": b.get("sponsor"), "sponsorParty": b.get("sponsorParty"),
            "cosponsorCount": b.get("cosponsorCount"), "cosponsorParties": b.get("cosponsorParties"),
            "floorVotes": [votes[v] for v in b.get("floorVotes") or [] if v in votes],
            "newsMentions": news,
            "news": {"count": news, "capped": nc.get("capped"), "checked": nc.get("checked"),
                     "title": nc.get("searchTitle"), "source": nc.get("source")} if nc else None,
        })
    out.sort(key=lambda r: ((r["latestAction"] or {}).get("date") or "", r["id"]), reverse=True)
    counts = {k: sum(1 for r in out if k in r["reasons"]) for k in ("floor_vote", "cosponsors", "news", "became_law")}
    write_json("major_bills.json", {
        "generated": now_iso(),
        "congress": congress,
        "rules": cfg.get("rules"),
        "config": CONFIG_URL,
        "counts": counts,
        "notes": [f"newsMentions = news articles in the last {window} days (GDELT), counted for {len(news_counts)} bills; "
                  "null = not counted (many bill names can't be recognized; see news/bills.json), so a bill with null cannot be major from news."],
        "bills": out,
    }, compact=True)
    print(f"    {len(out)} major bills: {counts}", flush=True)
    return {"items": len(out), "warnings": warnings}
