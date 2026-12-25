"""Fairness report: how scores, promise statuses and coverage compare by party and chamber.

It only counts and describes. Nothing here feeds back into any score, and no rule is tuned
to make groups come out equal. Groups smaller than `fairness.min_group` (config/scoring.yaml)
are marked `small` so the site can say the comparison is not reliable yet.

Reads: index.json, people/*.json, votes/ (who held each chamber last Congress), meters.json, ai/promises/*.json, ai/news/*.json, news/*.json,
config/judgment_calls.yaml. Writes: fairness.json (shape in docs/DATA.md).
"""
from __future__ import annotations

import statistics
from datetime import date

import scoring
from common import DATA_DIR, congress_on, eastern_now, load_config, now_iso, read_json, write_json

NAME = "fairness"
REPO = "https://github.com/mattridenour56/politics-dashboard/blob/main/"
METERS = ("attendance", "partyLine", "effectiveness", "bipartisanship", "donorSources", "promiseAdherence")
FLAGGED = ("moved_against", "broken")


def group_ids(p: dict) -> list[str]:
    """Each member counts in their party's total and in their party's chamber group."""
    party = p.get("party") or "none"
    return [f"all-{party}", f"{p['chamber']}-{party}"]


def build_groups(members: list[dict]) -> list[dict]:
    """Groups that have members, in a fixed order (parties by name, never by score)."""
    parties = sorted({p.get("party") or "none" for p in members})
    out = []
    for chamber in ("all", "house", "senate"):
        for party in parties:
            gid = f"{chamber}-{party}"
            ids = [p["id"] for p in members if gid in group_ids(p)]
            if ids:
                out.append({"id": gid, "chamber": chamber, "party": party, "ids": ids})
    return out


def spread(values: list[float]) -> dict:
    """Median, average and the middle half of a list of scores (None when empty)."""
    if not values:
        return {"median": None, "average": None, "low": None, "high": None}
    if len(values) == 1:
        low = high = values[0]
    else:
        q = statistics.quantiles(values, n=4, method="inclusive")
        low, high = q[0], q[2]
    r = lambda v: round(v, 1)  # noqa: E731
    return {"median": r(statistics.median(values)), "average": r(statistics.fmean(values)), "low": r(low), "high": r(high)}


def promise_row(ids: list[str], files: dict[str, dict], statuses: list[str]) -> dict:
    mine = [files[i] for i in ids if i in files]
    live = [p for f in mine for p in f.get("promises") or [] if not p.get("retired")]
    by = {s: sum(p.get("status") == s for p in live) for s in statuses}
    outcome: dict[str, int] = {}
    for f in mine:
        outcome[f.get("status") or "unknown"] = outcome.get(f.get("status") or "unknown", 0) + 1
    return {"reviewed": len(mine), "outcomes": outcome, "promises": len(live), "byStatus": by}


def control_now(people: list[dict], caucus_with: dict[str, str | None]) -> dict[str, str | None]:
    """Party holding most seats in each chamber (D, R, or None when neither does).

    Independents count with the party they caucus with; delegates cannot vote on bills and are
    left out; an evenly split Senate goes to the Vice President's party.
    """
    out: dict[str, str | None] = {}
    for ch in ("house", "senate"):
        seats = {"D": 0, "R": 0}
        for p in people:
            if p.get("chamber") != ch or (ch == "house" and p.get("role") != "Representative"):
                continue
            side = p.get("party") if p.get("party") in seats else {"Democrat": "D", "Republican": "R"}.get(caucus_with.get(p["id"]) or "")
            if side:
                seats[side] += 1
        if seats["D"] != seats["R"]:
            out[ch] = max(seats, key=lambda k: seats[k])
        else:
            vp = next((p.get("party") for p in people if p["id"] == "vice-president"), None)
            out[ch] = vp if ch == "senate" and seats["D"] else None
    return out


def control_at_last_vote(votes_file: dict | None) -> str | None:
    """Party with more than half of the members listed on a chamber's last stored roll call."""
    votes = (votes_file or {}).get("votes") or []
    if not votes:
        return None
    seats = {p: sum(t.values()) for p, t in (votes[-1].get("byParty") or {}).items()}
    return next((p for p in ("D", "R") if seats.get(p, 0) * 2 > sum(seats.values())), None)


def call_row(c: dict, person: dict | None, f: dict | None, cfg: dict, today: date, term_start: str | None = None) -> dict:
    """A judgment call with the member's score as it is, and with the other reading."""
    ids = set(c.get("promises") or [])
    promises = [p for p in (f or {}).get("promises") or [] if not p.get("retired")]
    alt = c.get("alternative")
    now = other = None
    if promises:
        now = scoring.promise_adherence(promises, cfg, today, term_start)["score"]
        if alt == "leave_out":
            other = scoring.promise_adherence([p for p in promises if p["id"] not in ids], cfg, today, term_start)["score"]
        elif alt:
            other = scoring.promise_adherence([{**p, "status": alt} if p["id"] in ids else p for p in promises],
                                              cfg, today, term_start)["score"]
    return {
        "person": c["person"], "name": (person or f or {}).get("name"), "party": (person or {}).get("party"),
        "chamber": (person or {}).get("chamber"), "current": person is not None,
        "promises": [{"id": p["id"], "text": p.get("text"), "status": p.get("status"), "source": p.get("source")}
                     for p in promises if p["id"] in ids],
        "call": c["call"], "why": c["why"], "other": c["other"], "alternative": alt,
        "score": now, "scoreOther": other, "added": str(c.get("added")),
        "file": f"data/ai/promises/{c['person']}.json",
    }


def run() -> dict:
    warnings: list[str] = []
    cfg = scoring.load_scoring_config()
    min_group = int((cfg.get("fairness") or {}).get("min_group", 10))
    statuses = list((cfg.get("promise_adherence") or {}).get("status_points") or {})
    index = read_json("index.json") or {}
    people = index.get("people") or []
    members = [p for p in people if p.get("chamber") in ("house", "senate")]
    if not members:
        raise RuntimeError("index.json lists no members of Congress; run the members step first.")
    by_id = {p["id"]: p for p in members}
    scores = (read_json("meters.json") or {}).get("members") or {}
    today = eastern_now().date()
    congress = index.get("congress") or congress_on(today)   # the Congress the roster is for
    caucus_with = {p["id"]: (read_json(f"people/{p['id']}.json", default=None) or {}).get("caucusWith")
                   for p in members if p.get("party") not in ("D", "R")}
    control = [{"congress": congress, **control_now(people, caucus_with)}]
    if (read_json(f"votes/house-{congress - 1}.json", default=None) or {}).get("votes"):
        control.append({"congress": congress - 1, **{ch: control_at_last_vote(read_json(f"votes/{ch}-{congress - 1}.json", default=None))
                                                     for ch in ("house", "senate")}})

    promise_files = {f.stem: read_json(f"ai/promises/{f.name}") for f in sorted(DATA_DIR.glob("ai/promises/*.json"))}
    summaries = {f.stem for f in DATA_DIR.glob("ai/news/*.json")}
    stories = {pid: len((read_json(f"news/{pid}.json", default=None) or {}).get("items") or []) for pid in by_id}

    groups = []
    for g in build_groups(members):
        ids = g.pop("ids")
        meters = {}
        for m in METERS:
            vals = [scores[i][m] for i in ids if (scores.get(i) or {}).get(m) is not None]
            meters[m] = {"scored": len(vals), "small": len(vals) < min_group, **spread(vals)}
        pr = promise_row(ids, promise_files, statuses)
        groups.append({**g, "members": len(ids), "meters": meters,
                       "promises": {**pr, "small": pr["reviewed"] < min_group},
                       "news": {"withSummary": sum(i in summaries for i in ids),
                                "withStories": sum(stories[i] > 0 for i in ids),
                                "medianStories": statistics.median([stories[i] for i in ids])}})

    flagged = []
    for pid, f in promise_files.items():
        if pid not in by_id:
            continue
        for p in f.get("promises") or []:
            if p.get("status") in FLAGGED and not p.get("retired"):
                last = (p.get("progress") or [{}])[-1]
                flagged.append({"person": pid, "name": by_id[pid]["name"], "party": by_id[pid].get("party"),
                                "chamber": by_id[pid]["chamber"], "id": p["id"], "text": p.get("text"),
                                "status": p["status"], "summary": last.get("summary"), "date": last.get("date")})

    calls = []
    for c in load_config("judgment_calls.yaml").get("calls") or []:
        f = promise_files.get(c["person"])
        if f is None:
            warnings.append(f"judgment_calls.yaml: {c['person']} has no promise file; skipped.")
            continue
        missing = set(c.get("promises") or []) - {p["id"] for p in f.get("promises") or []}
        if missing:
            warnings.append(f"judgment_calls.yaml: {', '.join(sorted(missing))} not found.")
        term = (read_json(f"people/{c['person']}.json", default=None) or {}).get("term") or {}
        calls.append(call_row(c, by_id.get(c["person"]), f, cfg, today, term.get("start")))

    write_json("fairness.json", {
        "generated": now_iso(), "minGroup": min_group, "control": control,
        "config": REPO + "config/scoring.yaml", "callsConfig": REPO + "config/judgment_calls.yaml",
        "sources": {"meters": "data/meters.json", "people": "data/index.json", "promises": "data/ai/promises/",
                    "news": "data/news/", "summaries": "data/ai/news/"},
        "groups": groups, "flagged": flagged, "calls": calls,
    })
    reviewed = sum(pid in by_id for pid in promise_files)
    print(f"    {len(groups)} groups; {reviewed} of {len(members)} members' promises reviewed", flush=True)
    return {"items": len(members), "warnings": warnings}
