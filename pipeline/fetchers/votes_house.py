"""House roll-call votes for the current Congress (and, just after a new one begins, the last votes of the old one).

Source: the House Clerk's roll-call XML, https://clerk.house.gov/evs/{year}/roll{NNN}.xml
(one file per vote, numbered from 1 each calendar year). The Clerk's old year index page
(evs/{year}/index.asp) no longer exists, so we walk forward from the last roll number already
stored until the Clerk answers "not found" (a 404, or a tiny placeholder file with no vote in it). If the Clerk fails for a roll call, the Congress.gov
API /house-vote endpoint is used as a fallback (needs CONGRESS_API_KEY).

Writes: votes/house-{congress}.json (shape in docs/DATA.md).
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime

from common import (congress_api_get, congress_on, congress_years, env_key, eastern_now, http_get, load_pipeline_config,
                    ordinal, wrap_up_congress)
from fetchers.votestore import NotThisCongress, VoteStore, code_for, parse_bill_ref, party_breakdown, totals

NAME = "votes_house"
XML_URL = "https://clerk.house.gov/evs/{year}/roll{roll:03d}.xml"
SOURCES = {
    "rollCalls": "https://clerk.house.gov/Votes",
    "xml": "https://clerk.house.gov/evs/{year}/roll{NNN}.xml",
    "fallback": "https://api.congress.gov/v3/house-vote",
}


def _text(el: ET.Element | None, path: str) -> str | None:
    if el is None:
        return None
    found = el.find(path)
    if found is None or found.text is None:
        return None
    return " ".join(found.text.split()) or None


def parse_clerk_xml(body: bytes, congress: int, session: int, roll: int, url: str) -> tuple[dict, dict, dict]:
    """Returns (record, positions {bioguide: code}, member info {bioguide: {...}})."""
    root = ET.fromstring(body)
    meta = root.find("vote-metadata")
    if _text(meta, "congress") not in (None, str(congress)):
        raise NotThisCongress(f"the Clerk's file is for Congress {_text(meta, 'congress')}, not {congress}")
    date = datetime.strptime(_text(meta, "action-date") or "", "%d-%b-%Y").date().isoformat()
    time_el = meta.find("action-time") if meta is not None else None
    legis = _text(meta, "legis-num")
    positions: dict[str, str] = {}
    info: dict[str, dict] = {}
    parties: dict[str, str] = {}
    for rv in root.iter("recorded-vote"):
        leg = rv.find("legislator")
        if leg is None or not leg.get("name-id"):
            continue
        pid = leg.get("name-id")
        positions[pid] = code_for(_text(rv, "vote"))
        parties[pid] = leg.get("party") or "?"
        info[pid] = {"name": leg.get("unaccented-name") or (leg.text or "").strip(), "party": leg.get("party"), "state": leg.get("state")}
    record = {
        "id": f"h{congress}-{session}-{roll}",
        "session": session,
        "roll": roll,
        "date": date,
        "time": time_el.get("time-etz") if time_el is not None else None,
        "question": _text(meta, "vote-question"),
        "type": _text(meta, "vote-type"),
        "result": _text(meta, "vote-result"),
        "description": _text(meta, "vote-desc"),
        "document": legis,
        "bill": parse_bill_ref(legis, congress),
        "totals": totals(positions),
        "byParty": party_breakdown(positions, parties),
        "source": url,
    }
    return record, positions, info


def _fallback(congress: int, session: int, roll: int) -> tuple[dict, dict, dict] | None:
    """Same output as parse_clerk_xml, from the Congress.gov API. None if not found."""
    head = congress_api_get(f"house-vote/{congress}/{session}/{roll}", allow_status=(404,))
    if not isinstance(head, dict):
        return None
    v = head.get("houseRollCallVote") or {}
    members = congress_api_get(f"house-vote/{congress}/{session}/{roll}/members", {"limit": 500})
    results = (members.get("houseRollCallVoteMemberVotes") or {}).get("results") or []
    positions, info, parties = {}, {}, {}
    for r in results:
        pid = r.get("bioguideID")
        if not pid:
            continue
        positions[pid] = code_for(r.get("voteCast"))
        parties[pid] = r.get("voteParty") or "?"
        info[pid] = {"name": r.get("lastName"), "party": r.get("voteParty"), "state": r.get("voteState")}
    legis = f"{v.get('legislationType') or ''} {v.get('legislationNumber') or ''}".strip() or None
    start = v.get("startDate") or ""
    record = {
        "id": f"h{congress}-{session}-{roll}",
        "session": session, "roll": roll,
        "date": start[:10] or None, "time": start[11:16] or None,
        "question": v.get("voteQuestion"), "type": v.get("voteType"), "result": v.get("result"),
        "description": None, "document": legis, "bill": parse_bill_ref(legis, congress),
        "totals": totals(positions), "byParty": party_breakdown(positions, parties),
        "source": v.get("sourceDataURL") or f"https://api.congress.gov/v3/house-vote/{congress}/{session}/{roll}",
    }
    return record, positions, info


def run() -> dict:
    warnings: list[str] = []
    now = eastern_now()
    ended = wrap_up_congress(now)
    if ended and VoteStore("house", ended).votes:  # only finish a Congress we already follow
        update(ended, now, warnings)
    return {"items": update(congress_on(now), now, warnings), "warnings": warnings}


def update(congress: int, now: datetime, warnings: list[str]) -> int:
    """Fetch one Congress's new roll calls; returns how many are stored."""
    cfg = load_pipeline_config().get("votes", {})
    store = VoteStore("house", congress)
    added = 0
    for session, year in enumerate(congress_years(congress), start=1):
        if year > now.year:
            break
        roll = store.last_roll(session) + 1
        missing = 0
        while missing < int(cfg.get("house_stop_after_missing", 2)):
            url = XML_URL.format(year=year, roll=roll)
            parsed = None
            try:
                # No disk cache here: a roll number that doesn't exist yet must be asked again next run.
                resp = http_get(url, min_interval=0.3, allow_status=(404,))
                body = resp.content  # type: ignore[union-attr]
                # A missing roll answers 404, or 200 with a tiny placeholder like
                # <xml>Error sanitizing file "roll400.xml". Please try again.</xml>
                if resp.status_code == 404 or b"<rollcall-vote" not in body:  # type: ignore[union-attr]
                    missing += 1
                    roll += 1
                    continue
                parsed = parse_clerk_xml(body, congress, session, roll, url)
            except Exception as e:  # Clerk down or bad XML -> try Congress.gov
                if env_key("CONGRESS_API_KEY"):
                    try:
                        parsed = _fallback(congress, session, roll)
                        warnings.append(f"House roll {year}-{roll}: Clerk failed ({e}); used Congress.gov.")
                    except Exception as e2:
                        warnings.append(f"House roll {year}-{roll}: Clerk and Congress.gov both failed ({e2}).")
                else:
                    warnings.append(f"House roll {year}-{roll}: Clerk failed ({e}); no API key for fallback.")
                if parsed is None:
                    break  # stop here; next run resumes from this number
            missing = 0
            record, positions, info = parsed
            for pid, i in info.items():
                store.member_column(pid, i)
            store.add(record, positions)
            added += 1
            roll += 1
            if added % 100 == 0:
                print(f"    {added} House votes added (session {session}, roll {roll - 1})", flush=True)
                store.save(SOURCES)  # checkpoint so a crash keeps progress
    store.save(SOURCES)
    print(f"    {ordinal(congress)} Congress: added {added} new House votes; {len(store.votes)} stored", flush=True)
    return len(store.votes)
