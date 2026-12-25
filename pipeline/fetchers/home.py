"""Small file behind the home page, so visitors don't download every vote and bill to see it.

Reads: votes/{chamber}-{congress}.json and major_bills.json (already fetched).
Writes: home.json (a few KB; shape in docs/DATA.md). List lengths: `dashboard` in config/scoring.yaml.
"""
from __future__ import annotations

from common import congress_on, congress_start, eastern_now, load_config, now_iso, ordinal, read_json, write_json

NAME = "home"


def missed_votes(files: list[dict], since: str, top_n: int) -> list[dict]:
    """Members who did not vote on the most roll calls since a date, most first.

    Vote codes: "V" = not voting, "." = not a member when the vote was held (not counted).
    """
    rows: dict[str, dict] = {}
    for f in files:
        ids = [m["id"] for m in f.get("members") or []]
        for v in f.get("votes") or []:
            if v["date"] < since:
                continue
            for pid, code in zip(ids, v["positions"]):
                if code == ".":
                    continue
                r = rows.setdefault(pid, {"id": pid, "missed": 0, "held": 0})
                r["held"] += 1
                r["missed"] += code == "V"
    out = [r for r in rows.values() if r["missed"]]
    out.sort(key=lambda r: (-r["missed"], -r["held"], r["id"]))
    return out[:top_n]


def run() -> dict:
    now = eastern_now()
    congress = congress_on(now)
    knobs = load_config("scoring.yaml").get("dashboard") or {}
    # This month; in the January a Congress begins, from its first day (the vote files start there).
    since = max(now.date().replace(day=1), congress_start(congress)).isoformat()
    files = [f for f in (read_json(f"votes/{ch}-{congress}.json", default=None) for ch in ("house", "senate")) if f]
    major = read_json("major_bills.json", default=None) or {}
    bills = major.get("bills") or []
    keys = ("id", "label", "title", "url", "stage", "latestAction")
    data = {
        "generated": now_iso(), "congress": congress,
        # null (not an empty list) when there are no vote files to count yet
        "missed": {"since": since, "rollCalls": sum(v["date"] >= since for f in files for v in f["votes"]), "members": missed_votes(files, since, int(knobs.get("home_missed_votes_top_n", 10)))} if files else None,
        "major": {"total": len(bills), "config": major.get("config"),
                  "bills": [{k: b.get(k) for k in keys} for b in bills[:int(knobs.get("home_major_bills_n", 8))]]} if major else None,
    }
    write_json("home.json", data)
    warnings = [] if files else [f"No vote files for the {ordinal(congress)} Congress yet."]
    return {"items": len(data["major"]["bills"]) if data["major"] else 0, "warnings": warnings}
