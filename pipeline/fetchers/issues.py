"""Congressional action per tracked issue (the "Congress" side of the Issues page).

Reads (no downloads): config/issues.yaml, bills/{congress}.json, votes/*-{congress}.json,
major_bills.json and news/bills.json (for popular/short titles).

A bill belongs to an issue when one of the issue's keywords starts a word in its title
(official or popular title) AND, if the bill has a policy area, that area is one of the
issue's policy_areas. Rules and words are in config/issues.yaml.

The "public opinion" side is ai/polls.json, written monthly by the Phase 7 Claude task.

Writes: issues.json (shape in docs/DATA.md).
"""
from __future__ import annotations

import re

from common import congress_on, eastern_now, load_config, now_iso, read_json, write_json

NAME = "issues"
CONFIG_URL = "https://github.com/mattridenour56/politics-dashboard/blob/main/config/issues.yaml"
STAGES = ["introduced", "committee_action", "reported", "passed_one_chamber", "passed_both", "became_law"]


def keyword_pattern(words: list[str]) -> re.Pattern | None:
    """Word-start match; a keyword ending in a space must be a whole word ("ai " matches "AI" not "aid")."""
    parts = []
    for w in words or []:
        whole = w.endswith(" ")
        w = w.strip()
        if not w:
            continue
        parts.append(r"(?<![a-z0-9])" + re.escape(w.lower()) + (r"(?![a-z0-9])" if whole else ""))
    return re.compile("|".join(parts), re.I) if parts else None


def matches(issue: dict, title: str, policy_area: str | None, pats: dict) -> bool:
    inc, exc = pats["inc"], pats["exc"]
    t = title.lower()
    if not inc or not inc.search(t):
        return False
    if exc and exc.search(t):
        return False
    areas = issue.get("policy_areas") or []
    return not (policy_area and areas and policy_area not in areas)


def run() -> dict:
    warnings: list[str] = []
    cfg = load_config("issues.yaml")
    issues = cfg.get("issues") or []
    max_list = int(cfg.get("max_bills_listed", 40))
    now = eastern_now()
    congress = congress_on(now)
    bills_file = read_json(f"bills/{congress}.json", default=None)
    if bills_file is None:
        raise RuntimeError(f"bills/{congress}.json is missing; run the bills step first.")
    bills = bills_file.get("bills") or []   # empty in the first days of a new Congress
    major = {b["id"]: b for b in (read_json("major_bills.json", default=None) or {}).get("bills") or []}
    popular = {r["id"]: r.get("searchTitle") for r in (read_json("news/bills.json", default=None) or {}).get("bills") or []
               if r.get("searchTitle")}
    votes = {}
    for ch in ("house", "senate"):
        for v in (read_json(f"votes/{ch}-{congress}.json", default=None) or {}).get("votes") or []:
            votes[v["id"]] = {"id": v["id"], "chamber": ch, "date": v.get("date"), "question": v.get("question"),
                              "result": v.get("result"), "totals": v.get("totals"), "byParty": v.get("byParty"),
                              "source": v.get("source")}

    out = []
    for issue in issues:
        pats = {"inc": keyword_pattern(issue.get("keywords")), "exc": keyword_pattern(issue.get("exclude_keywords"))}
        hits = []
        for b in bills:
            title = " | ".join(x for x in (b.get("title"), popular.get(b["id"])) if x)
            if matches(issue, title, b.get("policyArea"), pats):
                hits.append(b)
        by_stage = {s: 0 for s in STAGES}
        for b in hits:
            if b.get("stage") in by_stage:
                by_stage[b["stage"]] += 1
        voted = [b for b in hits if b.get("floorVotes")]
        hits.sort(key=lambda b: (b["id"] in major,
                                 STAGES.index(b["stage"]) if b.get("stage") in STAGES else -1,
                                 b.get("cosponsorCount") or 0,
                                 (b.get("latestAction") or {}).get("date") or ""), reverse=True)
        listed = []
        for b in hits[:max_list]:
            listed.append({
                "id": b["id"], "label": b["label"], "title": b.get("title"), "popularTitle": popular.get(b["id"]),
                "url": b["url"], "stage": b.get("stage"), "policyArea": b.get("policyArea"),
                "introduced": b.get("introduced"), "latestAction": b.get("latestAction"),
                "sponsor": b.get("sponsor"), "sponsorParty": b.get("sponsorParty"),
                "cosponsorCount": b.get("cosponsorCount"), "cosponsorParties": b.get("cosponsorParties"),
                "major": b["id"] in major, "newsMentions": (major.get(b["id"]) or {}).get("newsMentions"),
                "votes": [votes[v] for v in b.get("floorVotes") or [] if v in votes][-6:],
                "voteCount": len(b.get("floorVotes") or []),
            })
        out.append({
            "id": issue["id"], "name": issue["name"], "description": issue.get("description"),
            "proMeans": issue.get("pro_means"), "conMeans": issue.get("con_means"),
            "keywords": issue.get("keywords") or [], "policyAreas": issue.get("policy_areas") or [],
            "counts": {"bills": len(hits), "major": sum(1 for b in hits if b["id"] in major),
                       "withFloorVote": len(voted), "floorVotes": sum(len(b.get("floorVotes") or []) for b in hits),
                       "byStage": by_stage},
            "bills": listed,
        })
        if bills and not hits:
            warnings.append(f"{issue['id']}: no bills matched; check its keywords in config/issues.yaml.")

    write_json("issues.json", {
        "generated": now_iso(), "congress": congress, "config": CONFIG_URL,
        "about": "Bills whose title matches an issue's keywords (and policy area), from Congress.gov via bills/"
                 f"{congress}.json; floor votes from the House Clerk and senate.gov. Opinion side: ai/polls.json.",
        "polls": "ai/polls.json",
        "stages": STAGES,
        "issues": out,
    })
    print("    " + ", ".join(f"{i['id']}={i['counts']['bills']}" for i in out), flush=True)
    return {"items": len(out), "warnings": warnings}
