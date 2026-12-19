"""Per-member summaries and meters (attendance, party line, effectiveness, bipartisanship).

Reads (no downloads): index.json, people/*.json, votes/{chamber}-{congress}.json,
bills/{congress}.json, money/{id}.json (weekly), ai/promises/{id}.json (written by the
Claude promise task) and config/scoring.yaml (all math in pipeline/scoring.py).

Writes (shapes in docs/DATA.md)
  - meters.json           compact scores for list pages
  - people/{id}.json      adds three sections: "votes", "legislation", "meters"
                          (the members fetcher keeps these when it rewrites the file)
"""
from __future__ import annotations

from datetime import date

import scoring
from common import congress_for, eastern_now, load_pipeline_config, now_iso, read_json, write_json
from fetchers.votestore import POSITION_CODES

NAME = "meters"
SITE_REPO = "https://github.com/mattridenour56/politics-dashboard/blob/main/"
CAUCUS_PARTY = {"Democrat": "D", "Republican": "R"}


def _vote_party(person: dict, cfg: dict) -> tuple[str | None, str]:
    """The party a member is compared with for party-line votes, and a label for it."""
    p = person.get("party")
    if p in ("D", "R"):
        return p, "Democrats" if p == "D" else "Republicans"
    caucus = CAUCUS_PARTY.get(person.get("caucusWith") or "")
    if caucus and cfg.get("party_line", {}).get("independents_use_caucus_party", True):
        return caucus, ("Democrats" if caucus == "D" else "Republicans") + " (the party they caucus with)"
    return None, "no party"


def _is_speaker(person: dict) -> bool:
    return any("speaker of the house" in (l.get("title") or "").lower() and not l.get("end")
               for l in person.get("leadership") or [])


def money_cycles(money: dict) -> list[dict]:
    """Per-cycle inputs for scoring.donor_sources from a money/{id}.json file, newest first."""
    out = []
    for cyc in money.get("cycles") or []:
        sec = (money.get("byCycle") or {}).get(str(cyc)) or {}
        t = sec.get("totals")
        if not t:
            continue
        bs = sec.get("byState") or {}
        out.append({
            "cycle": cyc, "receipts": t.get("receipts"), "contributions": t.get("contributions"),
            "individualUnitemized": t.get("individualUnitemized"), "individualItemized": t.get("individualItemized"),
            "pac": t.get("pac"),
            "homeStateItemizedShare": (bs["home"] / bs["itemizedTotal"]) if bs.get("itemizedTotal") else None,
        })
    return out


def run() -> dict:
    warnings: list[str] = []
    cfg = scoring.load_scoring_config()
    pcfg = load_pipeline_config()
    now = eastern_now()
    today: date = now.date()
    congress = congress_for(now.year, now.month, now.day)
    index = read_json("index.json", default={}) or {}
    members = [p for p in index.get("people", []) if p["chamber"] in ("house", "senate")]
    people = {p["id"]: (read_json(f"people/{p['id']}.json", default=None) or {}) for p in members}

    # ---- votes: per-vote party majorities, computed once
    chambers = {}
    for ch in ("house", "senate"):
        data = read_json(f"votes/{ch}-{congress}.json", default=None)
        if not data:
            warnings.append(f"No {ch} vote file for the {congress}th Congress yet; attendance and party line left empty.")
            chambers[ch] = None
            continue
        party_of_col = [m.get("party") for m in data["members"]]
        col = {m["id"]: i for i, m in enumerate(data["members"])}
        stats = []
        for v in data["votes"]:
            pos = v["positions"]
            stats.append(scoring.party_positions((party_of_col[i], pos[i]) for i in range(len(pos))))
        chambers[ch] = {"data": data, "col": col, "stats": stats}

    # ---- bills
    bills_file = read_json(f"bills/{congress}.json", default=None) or {}
    bills = bills_file.get("bills") or []
    if not bills:
        warnings.append("No bills file yet; effectiveness and bipartisanship left empty.")
    party_cmp = {pid: _vote_party(p, cfg)[0] for pid, p in people.items()}
    sponsored: dict[str, list] = {}
    cosponsored: dict[str, list] = {}
    for b in bills:
        if b.get("sponsor"):
            sponsored.setdefault(b["sponsor"], []).append(b)
        for c in b.get("cosponsors") or []:
            cosponsored.setdefault(c, []).append(b)

    def side(pid: str | None, letter: str | None) -> str | None:
        if pid and pid in party_cmp:
            return party_cmp[pid]
        return letter if letter in ("D", "R") else None

    recent_n = int(pcfg.get("person_files", {}).get("recent_votes", 20))
    out_rows: dict[str, dict] = {}
    counts = {"attendance": 0, "partyLine": 0, "effectiveness": 0, "bipartisanship": 0, "donorSources": 0, "promiseAdherence": 0}
    for m in members:
        pid = m["id"]
        person = people[pid]
        if not person:
            continue
        party, party_label = _vote_party(person, cfg)
        ch = chambers.get(m["chamber"])
        meters: dict[str, dict] = {}
        votes_section = None
        if ch and pid in ch["col"]:
            i = ch["col"][pid]
            att_rows, pl_rows, recent = [], [], []
            for v, st in zip(ch["data"]["votes"], ch["stats"]):
                code = v["positions"][i] if i < len(v["positions"]) else "."
                if code == ".":
                    continue
                att_rows.append({"date": v["date"], "code": code})
                if party:
                    pl_rows.append({"date": v["date"], "code": code, "party": party, "positions": st})
                recent.append((v, code))
            na = None
            if _is_speaker(person) and cfg.get("attendance", {}).get("exclude_speaker", True):
                na = "The Speaker votes only at their own discretion, so attendance is not scored."
            meters["attendance"] = scoring.attendance(att_rows, cfg, today, not_applicable=na)
            meters["partyLine"] = (scoring.party_line(pl_rows, cfg, today, party_label=party_label) if party else
                                   scoring._meter(None, cfg, "Not in either major party's caucus; no party to compare with.", {}, enough=False))
            all_time = scoring.attendance(att_rows, {**cfg, "attendance": {**cfg.get("attendance", {}), "window_days": None, "min_votes_held": 0}}, today)
            pl_all = scoring.party_line(pl_rows, {**cfg, "party_line": {**cfg.get("party_line", {}), "window_days": None, "min_votes": 0}}, today,
                                        party_label=party_label) if party else None
            votes_section = {
                "congress": congress,
                "chamber": m["chamber"],
                "held": all_time["inputs"]["votesHeld"],
                "cast": all_time["inputs"]["votesCast"],
                "missed": all_time["inputs"]["votesMissed"],
                "present": all_time["inputs"]["presentAnswers"],
                "partyLinePct": pl_all["score"] if pl_all and pl_all["inputs"]["votesCounted"] else None,
                "note": "Counts cover this whole Congress; the meters use the window set in config/scoring.yaml.",
                "recent": [{
                    "id": v["id"], "date": v["date"], "question": v.get("question"), "description": v.get("description"),
                    "bill": v.get("bill"), "result": v.get("result"), "position": code,
                    "positionText": POSITION_CODES[code], "source": v.get("source"),
                } for v, code in reversed(recent[-recent_n:])],
                "source": f"data/votes/{m['chamber']}-{congress}.json",
            }
        else:
            msg = "No roll-call votes found for this member in this Congress yet."
            meters["attendance"] = scoring._meter(None, cfg, msg, {}, enough=False)
            meters["partyLine"] = scoring._meter(None, cfg, msg, {}, enough=False)

        # ---- bills
        my = sponsored.get(pid, [])
        cos = cosponsored.get(pid, [])
        if bills:
            meters["effectiveness"] = scoring.effectiveness(my, cfg)
            btypes = {t.upper() for t in cfg.get("bipartisanship", {}).get("bill_types") or []}
            keep = lambda b: not btypes or b["type"] in btypes  # noqa: E731
            a = {"same": 0, "other": 0}
            n_with = 0
            for b in filter(keep, my):
                sides = [side(c, None) for c in b.get("cosponsors") or []]
                sides = [s for s in sides if s]
                if sides:
                    n_with += 1
                for s in sides:
                    a["same" if s == party else "other"] += 1
            bb = {"same": 0, "other": 0}
            for b in filter(keep, cos):
                s = side(b.get("sponsor"), b.get("sponsorParty"))
                if s:
                    bb["same" if s == party else "other"] += 1
            meters["bipartisanship"] = (scoring.bipartisanship(a, bb, n_with, cfg) if party else
                                        scoring._meter(None, cfg, "Not in either major party's caucus; bipartisanship not scored.", {}, enough=False))
        legislation = {
            "congress": congress,
            "sponsoredCount": len(my),
            "cosponsoredCount": len(cos),
            "sponsored": [{
                "id": b["id"], "label": b["label"], "title": b.get("title"), "introduced": b.get("introduced"),
                "policyArea": b.get("policyArea"), "stage": b.get("stage"), "cosponsors": b.get("cosponsorCount"),
                "cosponsorParties": b.get("cosponsorParties"), "latestAction": b.get("latestAction"), "url": b["url"],
            } for b in sorted(my, key=lambda b: b.get("introduced") or "", reverse=True)],
            "cosponsored": [{
                "id": b["id"], "label": b["label"], "title": b.get("title"), "introduced": b.get("introduced"),
                "sponsor": b.get("sponsor"), "sponsorParty": b.get("sponsorParty"), "stage": b.get("stage"), "url": b["url"],
            } for b in sorted(cos, key=lambda b: b.get("introduced") or "", reverse=True)],
            "note": None if all(b.get("cosponsorsFrom") == "congress.gov" for b in cos + my) else
                    "Some cosponsor lists still come from current members' own lists; former members are missing until "
                    "the nightly run fetches those bills in detail.",
            "source": f"data/bills/{congress}.json",
        } if bills else None

        # ---- money (weekly money step writes money/{id}.json)
        money = read_json(f"money/{pid}.json", default=None)
        if money is None:
            meters["donorSources"] = scoring._meter(None, cfg, "Campaign-money data has not been fetched for this member yet.", {}, enough=False)
        else:
            meters["donorSources"] = scoring.donor_sources(money_cycles(money), cfg)
            if meters["donorSources"]["score"] is None and money.get("notes"):
                meters["donorSources"]["inputs"]["notes"] = money["notes"]
            meters["donorSources"]["inputs"]["committee"] = (money.get("committee") or {}).get("id")
            meters["donorSources"]["inputs"]["fetched"] = money.get("fetched")

        # ---- promises (Claude "promise rotation" task writes ai/promises/{id}.json)
        prom = read_json(f"ai/promises/{pid}.json", default=None)
        if prom is None:
            meters["promiseAdherence"] = scoring._meter(
                None, cfg, "Campaign promises have not been reviewed for this member yet (a few members are reviewed each day).",
                {}, enough=False)
        else:
            meters["promiseAdherence"] = scoring.promise_adherence(prom.get("promises") or [], cfg, today)
            meters["promiseAdherence"]["inputs"]["lastReview"] = prom.get("lastReview")
            meters["promiseAdherence"]["inputs"]["source"] = f"data/ai/promises/{pid}.json"
            if prom.get("note") and meters["promiseAdherence"]["score"] is None:
                meters["promiseAdherence"]["inputs"]["note"] = prom["note"]

        for k, mtr in meters.items():
            counts[k] += mtr["score"] is not None
        person["votes"] = votes_section
        person["legislation"] = legislation
        person["meters"] = {
            **meters,
            "computed": now_iso(),
            "config": SITE_REPO + "config/scoring.yaml",
            "configVersion": cfg.get("version"),
        }
        write_json(f"people/{pid}.json", person)
        out_rows[pid] = {k: mtr["score"] for k, mtr in meters.items()}

    write_json("meters.json", {
        "generated": now_iso(),
        "congress": congress,
        "configVersion": cfg.get("version"),
        "config": SITE_REPO + "config/scoring.yaml",
        "detail": "data/people/{id}.json -> meters (explanation and inputs)",
        "members": out_rows,
    }, compact=True)
    for k, n in counts.items():
        if k != "promiseAdherence" and n < len(out_rows) * 0.5 and bills:
            warnings.append(f"Only {n} of {len(out_rows)} members have a {k} score.")
    print(f"    meters for {len(out_rows)} members; scored: {counts}", flush=True)
    return {"items": len(out_rows), "warnings": warnings}
