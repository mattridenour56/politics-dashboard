"""Major legislation: bills that meet any rule in config/major_bills.yaml.

Reads (no downloads): bills/{congress}.json and votes/{chamber}-{congress}.json.
A bill is major if ANY rule is true:
  - it got a recorded roll-call vote in either chamber (any_floor_vote), unless its title
    matches floor_vote_exclude_title_keywords (procedural "rule" resolutions)
  - it has at least min_cosponsors cosponsors, unless its title matches exclude_title_keywords
  - it has at least min_news_mentions news mentions in news_window_days
    (newsMentions is null until Phase 6 adds news counts, so this rule never fires yet)
  - it became law (became_law)

Writes: major_bills.json (shape in docs/DATA.md).
"""
from __future__ import annotations

from common import congress_for, eastern_now, load_config, now_iso, read_json, write_json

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
    congress = congress_for(now.year, now.month, now.day)
    bills = (read_json(f"bills/{congress}.json", default=None) or {}).get("bills") or []
    if not bills:
        raise RuntimeError(f"bills/{congress}.json is missing or empty; run the bills step first.")
    votes = {}
    for ch in ("house", "senate"):
        for v in (read_json(f"votes/{ch}-{congress}.json", default=None) or {}).get("votes") or []:
            votes[v["id"]] = {"id": v["id"], "chamber": ch, "date": v["date"], "question": v.get("question"),
                              "result": v.get("result"), "source": v.get("source")}
    out = []
    for b in bills:
        news = None  # Phase 6 fills news counts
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
        })
    out.sort(key=lambda r: ((r["latestAction"] or {}).get("date") or "", r["id"]), reverse=True)
    counts = {k: sum(1 for r in out if k in r["reasons"]) for k in ("floor_vote", "cosponsors", "news", "became_law")}
    write_json("major_bills.json", {
        "generated": now_iso(),
        "congress": congress,
        "rules": cfg.get("rules"),
        "config": CONFIG_URL,
        "counts": counts,
        "notes": ["newsMentions is null until news counts arrive (Phase 6), so no bill is major from news yet."],
        "bills": out,
    }, compact=True)
    print(f"    {len(out)} major bills: {counts}", flush=True)
    return {"items": len(out), "warnings": warnings}
