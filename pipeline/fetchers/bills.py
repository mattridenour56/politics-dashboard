"""Bills and resolutions of the current Congress, with sponsors, cosponsors and how far each got.

Source: Congress.gov API v3 (needs CONGRESS_API_KEY; 5,000 requests/hour, so each run has a
request budget in config/pipeline.yaml).

How it stays cheap:
  1. First run: page through the full bill list (/bill/{congress}, ~85 requests) and every
     current member's sponsored and cosponsored lists (~1,800 requests). That alone gives
     title, policy area, latest action, sponsor and (current-member) cosponsors for each bill.
  2. Every run: ask only for bills updated since the last run (/bill?fromDateTime=...) and
     refresh those in detail (bill + its cosponsor list, 1-2 requests each).
  3. Leftover budget works through bills never fetched in detail, busiest first, so the
     cosponsor lists become complete (including former members) over a couple of weeks.
  4. Member lists are re-read every `refresh_member_lists_days` as a safety net.

`stage` (how far a bill got) is worked out from its latest action text, its public law
number, committee reports and our own roll-call files. It is approximate: Congress.gov's
full action history would cost one more request per bill.

Writes: bills/{congress}.json (shape in docs/DATA.md).
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone

from common import (api_requests_made, congress_api_get, congress_on, eastern_now, load_pipeline_config, now_iso, ordinal,
                    read_json, wrap_up_congress, write_json_records)
from fetchers.votestore import BILL_LABELS, BILL_TYPES, bill_id, bill_url

NAME = "bills"
STAGES = ["introduced", "committee_action", "reported", "passed_one_chamber", "passed_both", "became_law"]
SOURCES = {
    "api": "https://api.congress.gov/",
    "bills": "https://www.congress.gov/search?q=%7B%22congress%22%3A%5B%22{congress}%22%5D%7D",
}


# --------------------------------------------------------------------------- stage

def _chamber_of_passage_text(t: str) -> str | None:
    if re.search(r"passed senate|passed/agreed to in senate|agreed to in senate|message on senate action", t):
        return "senate"
    if re.search(r"passed house|passed/agreed to in house|agreed to in house|message on house action", t):
        return "house"
    return None


def stage_from_action(text: str | None, bill_type: str, laws: list | None = None,
                      reports: int | None = None) -> str:
    """Best guess at how far a bill got, from its latest action text alone."""
    t = (text or "").lower()
    origin = "senate" if bill_type.upper().startswith("S") else "house"
    simple = bill_type.upper() in ("HRES", "SRES")
    if laws or re.search(r"became (public|private) law|signed by president", t):
        return "became_law"
    if re.search(r"presented to president|cleared for white house|vetoed|pocket veto|conference report|resolving differences"
                 r"|enrolled bill signed|veto message", t):
        return "passed_both"
    passed = _chamber_of_passage_text(t)
    if passed:
        if simple:
            return "passed_one_chamber"
        return "passed_both" if passed != origin else "passed_one_chamber"
    if re.search(r"received in the (senate|house)|held at the desk|on passage passed|agreed to without amendment"
                 r"|resolution agreed to|motion to reconsider laid on the table", t):
        return "passed_one_chamber"
    # A House bill being handled in the Senate (or vice versa) already passed its own chamber.
    if origin == "house" and re.search(r"read twice|senate committee|placed on senate legislative calendar", t):
        return "passed_one_chamber"
    if origin == "senate" and re.search(r"referred to the house committee|house committee on|union calendar", t):
        return "passed_one_chamber"
    if reports or re.search(r"reported by|reported \(amended\)|reported to|ordered to be reported|reported with"
                            r"|placed on the union calendar|placed on the house calendar|placed on senate legislative calendar"
                            r"|discharged|considered under suspension|motion to suspend|cloture|motion to proceed"
                            r"|rule h\. ?res|provides for consideration", t):
        return "reported"
    if re.search(r"hearings? held|markup|mark-up|forwarded by subcommittee|subcommittee consideration", t):
        return "committee_action"
    return "introduced"


_PASS_Q = re.compile(r"on passage|suspend the rules and (pass|agree)|on agreeing to the (resolution|concurrent resolution)"
                     r"|on the (joint |concurrent )?resolution$|on the resolution|on the joint resolution", re.I)
_PASS_R = re.compile(r"passed|agreed to", re.I)
_BOTH_Q = re.compile(r"concur in the (senate|house) amendment|conference report|override the veto|veto message", re.I)


def chambers_passed_by_votes(votes: list[dict], chamber: str) -> dict[str, set]:
    """bill id -> {'house'|'senate'|'both'} from our own roll-call records."""
    out: dict[str, set] = {}
    for v in votes:
        b = v.get("bill")
        if not b:
            continue
        q, r = v.get("question") or "", v.get("result") or ""
        if not _PASS_R.search(r):
            continue
        if _BOTH_Q.search(q):
            out.setdefault(b["id"], set()).add("both")
        elif _PASS_Q.search(q) and "amendment" not in q.lower():
            out.setdefault(b["id"], set()).add(chamber)
    return out


def final_stage(rec: dict, passed: set | None) -> str:
    stage = stage_from_action((rec.get("latestAction") or {}).get("text"), rec["type"], rec.get("laws"),
                              rec.get("committeeReports"))
    if passed:
        origin = "senate" if rec["type"].startswith("S") else "house"
        simple = rec["type"] in ("HRES", "SRES")
        if "both" in passed or ("house" in passed and "senate" in passed):
            vote_stage = "passed_one_chamber" if simple else "passed_both"
        elif passed - {origin} and not simple:
            vote_stage = "passed_both"  # other chamber passed it, so its own chamber did first
        else:
            vote_stage = "passed_one_chamber"
        if STAGES.index(vote_stage) > STAGES.index(stage):
            stage = vote_stage
    return stage


# --------------------------------------------------------------------------- records

def _new_record(congress: int, typ: str, number: str | int) -> dict:
    typ = typ.upper()
    return {
        "id": bill_id(typ, number, congress), "congress": congress, "type": typ, "number": int(number),
        "label": f"{BILL_LABELS[typ]} {number}", "title": None, "introduced": None, "originChamber": None,
        "policyArea": None, "latestAction": None, "updated": None, "sponsor": None, "sponsorParty": None,
        "cosponsors": [], "cosponsorParties": {}, "cosponsorCount": None, "cosponsorsFrom": None,
        "laws": [], "committeeReports": None, "floorVotes": [], "stage": "introduced",
        "detailFetched": None, "stale": False, "url": bill_url(typ, number, congress),
    }


def _apply_list_item(rec: dict, item: dict, *, cosponsored: bool = False) -> None:
    """Copy a Congress.gov list (or detail) item onto our record.

    `cosponsored`: the item is from a member's cosponsored-legislation list. There,
    "introducedDate" is the day that member signed on, not the day the bill was
    introduced, so it must never be used as the introduced date.
    """
    rec["title"] = item.get("title") or rec["title"]
    if not cosponsored:
        rec["introduced"] = item.get("introducedDate") or rec["introduced"]
    rec["originChamber"] = item.get("originChamber") or rec["originChamber"]
    if item.get("policyArea"):
        rec["policyArea"] = item["policyArea"].get("name")
    la = item.get("latestAction")
    if la:
        rec["latestAction"] = {"date": la.get("actionDate"), "text": la.get("text")}
    rec["updated"] = item.get("updateDate") or rec["updated"]
    if item.get("laws"):
        rec["laws"] = [l.get("number") for l in item["laws"] if l.get("number")]


def _repair_introduced(bills: dict[str, dict], state: dict) -> int:
    """One-time repair of introduced dates stored before cosponsor sign-on dates were ignored.

    A wrong date cannot be told from a right one in our own file, so every date that may
    have come from a cosponsored list is cleared (null = not known) and the member lists
    are made due again: the sponsor's own list gives the real date in the same run. Bills
    still without a date after that go to the front of the detail queue.
    """
    if state.get("introducedDatesRepaired"):
        return 0
    cleared = 0
    for b in bills.values():
        if b["detailFetched"] is None and b["cosponsorsFrom"] == "member-lists" and b["introduced"]:
            b["introduced"] = None
            cleared += 1
    if cleared:
        state["memberListsFetched"] = None
        state.pop("memberListsDone", None)  # a half-done pass must start over
    state["introducedDatesRepaired"] = True
    return cleared


def _detail_queue(bills: dict[str, dict]) -> list[dict]:
    """Bills to fetch in detail: no introduced date first, then changed, then never-detailed (busiest first)."""
    stale = sorted((b for b in bills.values() if b["stale"]), key=lambda b: b["updated"] or "", reverse=True)
    fresh = sorted((b for b in bills.values() if not b["stale"] and b["detailFetched"] is None),
                   key=lambda b: (-(b["cosponsorCount"] or 0), b["introduced"] or ""))
    return sorted(stale + fresh, key=lambda b: b["introduced"] is not None)  # stable sort keeps the order above


def _page(path: str, key: str, params: dict, stop_page=None, *, may_be_missing: bool = False):
    """Yield items of a paged Congress.gov list. `stop_page(items)` true -> no more pages.

    `may_be_missing`: a 404 means an empty list (a Congress that has only just begun).
    """
    offset = 0
    while True:
        data = congress_api_get(path, {**params, "limit": 250, "offset": offset},
                                allow_status=(404,) if may_be_missing else ())
        if not isinstance(data, dict):
            return
        items = data.get(key) or []
        yield from items
        if stop_page and stop_page(items):
            return
        offset += len(items)
        if not items or not (data.get("pagination") or {}).get("next"):
            return


def _fetch_detail(rec: dict, warnings: list[str]) -> None:
    path = f"bill/{rec['congress']}/{rec['type'].lower()}/{rec['number']}"
    resp = congress_api_get(path, allow_status=(404,))
    if not isinstance(resp, dict):
        warnings.append(f"{rec['label']}: Congress.gov has no record (404).")
        rec["detailFetched"] = now_iso()[:10]
        rec["stale"] = False
        return
    d = resp.get("bill") or {}
    _apply_list_item(rec, d)
    sp = (d.get("sponsors") or [{}])[0]
    rec["sponsor"] = sp.get("bioguideId")
    rec["sponsorParty"] = sp.get("party")
    reports = d.get("committeeReports")
    rec["committeeReports"] = len(reports) if isinstance(reports, list) else (reports or {}).get("count", 0) if isinstance(reports, dict) else 0
    cos_info = d.get("cosponsors") or {}
    cos, parties = [], {}
    if cos_info.get("count"):
        for c in _page(path + "/cosponsors", "cosponsors", {}):
            if c.get("sponsorshipWithdrawnDate"):
                continue
            if c.get("bioguideId"):
                cos.append(c["bioguideId"])
                parties[c.get("party") or "?"] = parties.get(c.get("party") or "?", 0) + 1
    rec["cosponsors"] = cos
    rec["cosponsorParties"] = parties
    rec["cosponsorCount"] = len(cos)
    rec["cosponsorsFrom"] = "congress.gov"
    rec["detailFetched"] = now_iso()[:10]
    rec["stale"] = False


# --------------------------------------------------------------------------- run

def run() -> dict:
    warnings: list[str] = []
    cfg = load_pipeline_config().get("bills", {})
    deadline = time.time() + 60 * float(cfg.get("max_minutes_per_run", 50))
    now = eastern_now()
    items = update(congress_on(now), now, cfg, deadline, warnings)
    # Just after a new Congress begins, finish the old one with what is left of tonight's
    # budget: bills signed in January, and bills still waiting for their full detail.
    ended = wrap_up_congress(now)
    if ended and (read_json(f"bills/{ended}.json", default=None) or {}).get("bills"):
        try:
            update(ended, now, cfg, deadline, warnings, member_lists=False)
        except Exception as e:  # must not spoil the current Congress's bills
            warnings.append(f"{ordinal(ended)} Congress: could not finish its bills tonight ({e}).")
    return {"items": items, "warnings": warnings}


def update(congress: int, now: datetime, cfg: dict, deadline: float, warnings: list[str], *,
           member_lists: bool = True) -> int:
    """Bring one Congress's bills file up to date; returns how many bills it holds."""
    budget = int(cfg.get("max_requests_per_run", 3000))   # shared by every Congress updated in this run
    used = api_requests_made
    first_request = used()
    name = f"{ordinal(congress)} Congress"
    path = f"bills/{congress}.json"
    old = read_json(path, default=None) or {}
    state = old.get("state") or {}
    bills: dict[str, dict] = {b["id"]: b for b in old.get("bills") or []}
    run_started = datetime.now(timezone.utc).replace(microsecond=0)

    def rec_for(typ: str, number) -> dict | None:
        if not typ or typ.upper() not in BILL_TYPES or not number:
            return None
        bid = bill_id(typ, number, congress)
        if bid not in bills:
            bills[bid] = _new_record(congress, typ, number)
        return bills[bid]

    def save() -> None:
        _finish(bills, congress)
        recs = sorted(bills.values(), key=lambda b: (list(BILL_TYPES).index(b["type"]), b["number"]))
        head = {"generated": now_iso(), "congress": congress, "sources": {k: v.replace("{congress}", str(congress)) for k, v in SOURCES.items()},
                "state": state, "stages": STAGES}
        write_json_records(path, head, "bills", recs)

    # 1/2. Full list on the first run, otherwise just what changed.
    if not state.get("listUpdatedThrough"):
        print("    first run: reading the full bill list", flush=True)
        for it in _page(f"bill/{congress}", "bills", {"sort": "updateDate asc"}, may_be_missing=True):
            r = rec_for(it.get("type"), it.get("number"))
            if r:
                _apply_list_item(r, it)
        if not bills:  # a Congress that has only just begun; ask for the full list again next time
            save()
            print(f"    {name}: no bills yet", flush=True)
            return 0
        state["listUpdatedThrough"] = run_started.isoformat().replace("+00:00", "Z")
        save()
    else:
        since = datetime.fromisoformat(state["listUpdatedThrough"].replace("Z", "+00:00"))
        since -= timedelta(hours=float(cfg.get("change_feed_overlap_hours", 6)))
        changed = 0
        for it in _page(f"bill/{congress}", "bills", {
            "fromDateTime": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "toDateTime": run_started.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sort": "updateDate asc",
        }):
            r = rec_for(it.get("type"), it.get("number"))
            if r:
                if r["updated"] != it.get("updateDate") or r["detailFetched"] is None or (r["detailFetched"] or "") < (it.get("updateDate") or ""):
                    r["stale"] = True
                _apply_list_item(r, it)
                changed += 1
        state["listUpdatedThrough"] = run_started.isoformat().replace("+00:00", "Z")
        print(f"    {changed} bills changed since {since.isoformat()}", flush=True)

    # Laws (one request): anything enacted.
    for it in _page(f"law/{congress}", "bills", {}, may_be_missing=True):
        r = rec_for(it.get("type"), it.get("number"))
        if r:
            _apply_list_item(r, it)

    cleared = _repair_introduced(bills, state)
    if cleared:
        print(f"    re-checking {cleared} introduced dates that may be cosponsor sign-on dates", flush=True)

    # 3. Member lists (first run, then every N days). Resumable: progress is saved every
    #    25 members, so a run that is stopped part-way continues where it left off.
    last = state.get("memberListsFetched")
    in_progress = state.get("memberListsDone")
    due = in_progress is not None or not last or \
        (now.date() - datetime.fromisoformat(last).date()).days >= int(cfg.get("refresh_member_lists_days", 30))
    if due and member_lists:
        index = read_json("index.json", default={}) or {}
        members = [p for p in index.get("people", []) if p["chamber"] in ("house", "senate")]
        done_ids = set(in_progress or [])
        state["memberListsDone"] = sorted(done_ids)
        # Member lists are roughly newest first, but older Congresses' items (especially
        # amendments) are mixed in, so only stop after a whole page with nothing current.
        older = lambda items: not any(it.get("congress") == congress for it in items)  # noqa: E731
        todo = [m for m in members if m["id"] not in done_ids]
        print(f"    reading sponsored/cosponsored lists for {len(todo)} of {len(members)} members", flush=True)
        for i, m in enumerate(todo, 1):
            try:
                for it in _page(f"member/{m['id']}/sponsored-legislation", "sponsoredLegislation", {}, stop_page=older):
                    if it.get("congress") != congress:
                        continue
                    r = rec_for(it.get("type"), it.get("number"))
                    if r:
                        _apply_list_item(r, it)
                        if r["detailFetched"] is None:
                            r["sponsor"], r["sponsorParty"] = m["id"], m["party"]
                for it in _page(f"member/{m['id']}/cosponsored-legislation", "cosponsoredLegislation", {}, stop_page=older):
                    if it.get("congress") != congress:
                        continue
                    r = rec_for(it.get("type"), it.get("number"))
                    # Bills already fetched in detail have complete Congress.gov cosponsor lists.
                    if r and r["detailFetched"] is None:
                        _apply_list_item(r, it, cosponsored=True)
                        if m["id"] not in r["cosponsors"]:
                            r["cosponsors"] = sorted(r["cosponsors"] + [m["id"]])
                        r["cosponsorsFrom"] = "member-lists"
                state["memberListsDone"].append(m["id"])
            except Exception as e:
                warnings.append(f"Member lists for {m['id']} failed: {e}")
            if i % 25 == 0:
                print(f"    ... {i} members, {used()} requests", flush=True)
                save()
        state.pop("memberListsDone", None)
        state["memberListsFetched"] = now.date().isoformat()
        save()

    # 4. Detail, most needed first.
    done = 0
    for r in _detail_queue(bills):
        if used() >= budget or time.time() > deadline:
            break
        try:
            _fetch_detail(r, warnings)
            done += 1
        except Exception as e:
            warnings.append(f"{r['label']}: detail failed ({e}).")
        if done and done % 250 == 0:
            print(f"    ... {done} bills detailed, {used()} requests", flush=True)
            save()
    remaining = sum(1 for b in bills.values() if b["stale"] or b["detailFetched"] is None)
    state["detailBacklog"] = remaining
    state["lastRunRequests"] = used() - first_request
    if remaining:
        warnings.append(f"{name}: {remaining} bills still waiting for full detail (cosponsor lists from current members only); "
                        f"later runs continue (limits in config/pipeline.yaml).")
    save()
    print(f"    {name}: {len(bills)} bills; {done} detailed this run; backlog {remaining}; {used() - first_request} API requests", flush=True)
    return len(bills)


def _finish(bills: dict[str, dict], congress: int) -> None:
    """Attach our own floor votes, recompute stages and member-list cosponsor counts."""
    roster = (read_json("index.json", default={}) or {}).get("people", [])
    party_of: dict[str, str] = {}
    passed: dict[str, set] = {}
    floor: dict[str, list] = {}
    for chamber in ("house", "senate"):
        data = read_json(f"votes/{chamber}-{congress}.json", default=None) or {}
        votes = data.get("votes") or []
        party_of.update({m["id"]: m["party"] for m in data.get("members") or [] if m.get("party")})  # includes people who left
        for bid, s in chambers_passed_by_votes(votes, chamber).items():
            passed.setdefault(bid, set()).update(s)
        for v in votes:
            if v.get("bill"):
                floor.setdefault(v["bill"]["id"], []).append(v["id"])
    party_of.update({p["id"]: p["party"] for p in roster})
    for bid, r in bills.items():
        r["floorVotes"] = floor.get(bid, [])
        if r.get("cosponsorsFrom") == "member-lists":
            parties: dict[str, int] = {}
            for pid in r["cosponsors"]:
                parties[party_of.get(pid) or "?"] = parties.get(party_of.get(pid) or "?", 0) + 1
            r["cosponsorParties"] = parties
            r["cosponsorCount"] = len(r["cosponsors"])
        r["stage"] = final_stage(r, passed.get(bid))
