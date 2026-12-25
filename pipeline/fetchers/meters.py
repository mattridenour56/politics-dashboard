"""Per-member summaries and meters (attendance, party line, effectiveness, bipartisanship).

Reads (no downloads): index.json, people/*.json, votes/{chamber}-{congress}.json,
bills/{congress}.json, money/{id}.json (weekly), ai/promises/{id}.json (written by the
Claude promise task) and config/scoring.yaml (all math in pipeline/scoring.py).

Writes (shapes in docs/DATA.md)
  - meters.json           compact scores for list pages
  - people/{id}.json      adds "votes", "legislation", "meters", and "previousCongress" while
                          the Congress before this one has data
                          (the members fetcher keeps these when it rewrites the file)
"""
from __future__ import annotations

from datetime import date, timedelta

import scoring
from common import congress_on, congress_start, eastern_now, load_pipeline_config, now_iso, ordinal, read_json, write_json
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


def load_votes(chamber: str, congress: int) -> dict | None:
    """One chamber's vote file plus each vote's party majorities, computed once. None = no file."""
    data = read_json(f"votes/{chamber}-{congress}.json", default=None)
    if not data:
        return None
    party_of_col = [m.get("party") for m in data["members"]]
    stats = []
    for v in data["votes"]:
        pos = v["positions"]
        stats.append(scoring.party_positions((party_of_col[i], pos[i]) for i in range(len(pos))))
    return {"data": data, "col": {m["id"]: i for i, m in enumerate(data["members"])}, "stats": stats}


def vote_rows(block: dict | None, pid: str, party: str | None) -> list[dict]:
    """The member's votes in one file, oldest first; votes held while they were not a member are left out."""
    if not block or pid not in block["col"]:
        return []
    i = block["col"][pid]
    out = []
    for v, st in zip(block["data"]["votes"], block["stats"]):
        code = v["positions"][i] if i < len(v["positions"]) else "."
        if code != ".":
            out.append({"date": v["date"], "code": code, "party": party, "positions": st, "vote": v})
    return out


def vote_totals(rows: list[dict], party: str | None, party_label: str, cfg: dict, today: date) -> dict:
    """Plain counts over one whole Congress (no look-back window, no minimum)."""
    att = scoring.attendance(rows, {**cfg, "attendance": {**cfg.get("attendance", {}), "window_days": None, "min_votes_held": 0}}, today)["inputs"]
    pl = scoring.party_line(rows, {**cfg, "party_line": {**cfg.get("party_line", {}), "window_days": None, "min_votes": 0}}, today,
                            party_label=party_label) if party else None
    return {"held": att["votesHeld"], "cast": att["votesCast"], "missed": att["votesMissed"], "present": att["presentAnswers"],
            "partyLinePct": pl["score"] if pl and pl["inputs"]["votesCounted"] else None}


def as_speaker(person: dict, day: str) -> bool:
    return any(t["start"] <= day <= (t.get("end") or "9999") for t in person.get("speakerTerms") or [])


def by_member(bills: list[dict]) -> tuple[dict[str, list], dict[str, list]]:
    sponsored: dict[str, list] = {}
    cosponsored: dict[str, list] = {}
    for b in bills:
        if b.get("sponsor"):
            sponsored.setdefault(b["sponsor"], []).append(b)
        for c in b.get("cosponsors") or []:
            cosponsored.setdefault(c, []).append(b)
    return sponsored, cosponsored


def bipartisanship(my: list[dict], cos: list[dict], party: str, side, cfg: dict) -> dict:
    """side(member id, party letter) -> the party that person is counted with, or None."""
    btypes = {t.upper() for t in cfg.get("bipartisanship", {}).get("bill_types") or []}
    keep = lambda b: not btypes or b["type"] in btypes  # noqa: E731
    a = {"same": 0, "other": 0}
    n_with = 0
    for b in filter(keep, my):
        sides = [s for s in (side(c, None) for c in b.get("cosponsors") or []) if s]
        if sides:
            n_with += 1
        for s in sides:
            a["same" if s == party else "other"] += 1
    bb = {"same": 0, "other": 0}
    for b in filter(keep, cos):
        s = side(b.get("sponsor"), b.get("sponsorParty"))
        if s:
            bb["same" if s == party else "other"] += 1
    return scoring.bipartisanship(a, bb, n_with, cfg)


def sponsored_row(b: dict) -> dict:
    return {
        "id": b["id"], "label": b["label"], "title": b.get("title"), "introduced": b.get("introduced"),
        "policyArea": b.get("policyArea"), "stage": b.get("stage"), "cosponsors": b.get("cosponsorCount"),
        "cosponsorParties": b.get("cosponsorParties"), "latestAction": b.get("latestAction"), "url": b["url"],
    }


def newest_first(bills: list[dict]) -> list[dict]:
    return sorted(bills, key=lambda b: b.get("introduced") or "", reverse=True)


def run() -> dict:
    warnings: list[str] = []
    cfg = scoring.load_scoring_config()
    pcfg = load_pipeline_config()
    now = eastern_now()
    today: date = now.date()
    congress = congress_on(now)
    previous = congress - 1
    age = (today - congress_start(congress)).days
    index = read_json("index.json", default={}) or {}
    members = [p for p in index.get("people", []) if p["chamber"] in ("house", "senate")]
    people = {p["id"]: (read_json(f"people/{p['id']}.json", default=None) or {}) for p in members}

    # ---- votes. The Congress before this one is read too: the meters look back a set number of
    # days (config/scoring.yaml), which reaches past January 3 in the first year of a Congress.
    chambers = {ch: load_votes(ch, congress) for ch in ("house", "senate")}
    before = {ch: load_votes(ch, previous) for ch in ("house", "senate")}
    for ch, block in chambers.items():
        if not block:
            warnings.append(f"No {ch} vote file for the {ordinal(congress)} Congress yet.")

    # ---- bills
    bills_file = read_json(f"bills/{congress}.json", default=None)
    bills = (bills_file or {}).get("bills") or []
    old_bills = (read_json(f"bills/{previous}.json", default=None) or {}).get("bills") or []
    if not bills:
        warnings.append(f"No bills in the {ordinal(congress)} Congress yet.")
    party_cmp = {pid: _vote_party(p, cfg)[0] for pid, p in people.items()}
    sponsored, cosponsored = by_member(bills)
    old_sponsored, old_cosponsored = by_member(old_bills)
    # Party of people who left, for the previous Congress's bills only.
    left = {m["id"]: m.get("party") for block in before.values() if block for m in block["data"]["members"]}

    def side(pid: str | None, letter: str | None) -> str | None:
        if pid and pid in party_cmp:
            return party_cmp[pid]
        return letter if letter in ("D", "R") else None

    def old_side(pid: str | None, letter: str | None) -> str | None:
        return side(pid, letter or left.get(pid or ""))

    def look_back(section: str) -> bool:
        return bool(old_bills) and age < int(cfg.get(section, {}).get("previous_congress_days", 0))

    recent_n = int(pcfg.get("person_files", {}).get("recent_votes", 20))
    out_rows: dict[str, dict] = {}
    counts = {"attendance": 0, "partyLine": 0, "effectiveness": 0, "bipartisanship": 0, "donorSources": 0, "promiseAdherence": 0}
    for m in members:
        pid = m["id"]
        person = people[pid]
        if not person:
            continue
        party, party_label = _vote_party(person, cfg)
        meters: dict[str, dict] = {}
        rows = vote_rows(chambers[m["chamber"]], pid, party)
        old_rows = vote_rows(before[m["chamber"]], pid, party)
        votes_section = None
        if rows or old_rows:
            # A meter with no look-back window counts this Congress only.
            att_rows = (old_rows if cfg.get("attendance", {}).get("window_days") else []) + rows
            pl_rows = (old_rows if cfg.get("party_line", {}).get("window_days") else []) + rows
            na = None
            if cfg.get("attendance", {}).get("exclude_speaker", True):
                if _is_speaker(person):
                    na = "The Speaker votes only at their own discretion, so attendance is not scored."
                att_rows = [r for r in att_rows if not as_speaker(person, r["date"])]
            meters["attendance"] = scoring.attendance(att_rows, cfg, today, not_applicable=na)
            meters["partyLine"] = (scoring.party_line(pl_rows, cfg, today, party_label=party_label) if party else
                                   scoring._meter(None, cfg, "Not in either major party's caucus; no party to compare with.", {}, enough=False))
        else:
            msg = "No roll-call votes found for this member yet."
            meters["attendance"] = scoring._meter(None, cfg, msg, {}, enough=False)
            meters["partyLine"] = scoring._meter(None, cfg, msg, {}, enough=False)
        if rows:
            votes_section = {
                "congress": congress,
                "chamber": m["chamber"],
                **vote_totals(rows, party, party_label, cfg, today),
                "note": "Counts cover this whole Congress; the meters use the window set in config/scoring.yaml.",
                "recent": [{
                    "id": v["id"], "date": v["date"], "question": v.get("question"), "description": v.get("description"),
                    "bill": v.get("bill"), "result": v.get("result"), "position": code,
                    "positionText": POSITION_CODES[code], "source": v.get("source"),
                } for v, code in ((r["vote"], r["code"]) for r in reversed(rows[-recent_n:]))],
                "source": f"data/votes/{m['chamber']}-{congress}.json",
            }

        # ---- bills
        my = sponsored.get(pid, [])
        cos = cosponsored.get(pid, [])
        old_my = old_sponsored.get(pid, [])
        old_cos = old_cosponsored.get(pid, [])
        if bills or old_bills:
            if look_back("effectiveness"):
                from_day = congress_start(congress) + timedelta(days=int(cfg["effectiveness"]["previous_congress_days"]))
                note = (f"Bills from the {ordinal(congress)} Congress are scored from {from_day:%B} {from_day.day}, {from_day.year}, "
                        "once they have had time to move.")
                meters["effectiveness"] = scoring.from_previous_congress(
                    scoring.effectiveness(old_my, cfg), ordinal(previous), previous, note)
            else:
                meters["effectiveness"] = scoring.effectiveness(my, cfg)
            if party:
                mtr = bipartisanship(my, cos, party, side, cfg)
                if mtr["score"] is None and look_back("bipartisanship"):
                    old = bipartisanship(old_my, old_cos, party, old_side, cfg)
                    if old["score"] is not None:
                        mtr = scoring.from_previous_congress(
                            old, ordinal(previous), previous, f"Too few bills in the {ordinal(congress)} Congress so far.")
                meters["bipartisanship"] = mtr
            else:
                meters["bipartisanship"] = scoring._meter(
                    None, cfg, "Not in either major party's caucus; bipartisanship not scored.", {}, enough=False)
        legislation = {
            "congress": congress,
            "sponsoredCount": len(my),
            "cosponsoredCount": len(cos),
            "sponsored": [sponsored_row(b) for b in newest_first(my)],
            "cosponsored": [{
                "id": b["id"], "label": b["label"], "title": b.get("title"), "introduced": b.get("introduced"),
                "sponsor": b.get("sponsor"), "sponsorParty": b.get("sponsorParty"), "stage": b.get("stage"), "url": b["url"],
            } for b in newest_first(cos)],
            "note": None if all(b.get("cosponsorsFrom") == "congress.gov" for b in cos + my) else
                    "Some cosponsor lists still come from current members' own lists; former members are missing until "
                    "the nightly run fetches those bills in detail.",
            "source": f"data/bills/{congress}.json",
        } if bills_file else None

        # ---- the Congress before this one, kept short (the member page links to the full files)
        old_votes = None
        for ch in sorted(before, key=lambda c: c != m["chamber"]):  # someone who changed chambers voted in the other one
            r = vote_rows(before[ch], pid, party)
            if r:
                old_votes = {"chamber": ch, **vote_totals(r, party, party_label, cfg, today),
                             "source": f"data/votes/{ch}-{previous}.json"}
                break
        person.pop("previousCongress", None)
        if old_votes or old_my or old_cos:
            person["previousCongress"] = {
                "congress": previous,
                "votes": old_votes,
                "sponsoredCount": len(old_my), "cosponsoredCount": len(old_cos),
                "sponsored": [sponsored_row(b) for b in newest_first(old_my)],
                "source": f"data/bills/{previous}.json",
            }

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
            meters["promiseAdherence"] = scoring.promise_adherence(prom.get("promises") or [], cfg, today,
                                                                   (person.get("term") or {}).get("start"))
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
        # Congresses the site can load votes for, newest first.
        "voteFiles": [c for c, b in ((congress, chambers), (previous, before)) if all(b.values())],
        # Which Congress's bills the effectiveness meter scores (the last one, early in a new Congress).
        "effectivenessCongress": previous if look_back("effectiveness") else congress,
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
