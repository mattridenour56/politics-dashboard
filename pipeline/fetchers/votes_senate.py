"""Senate roll-call votes for the current Congress (and, just after a new one begins, the last votes of the old one).

Sources
  - Vote list: https://www.senate.gov/legislative/LIS/roll_call_lists/vote_menu_{congress}_{session}.xml
  - Each vote: https://www.senate.gov/legislative/LIS/roll_call_votes/vote{congress}{session}/vote_{congress}_{session}_{NNNNN}.xml
  - Senate XML names senators by lis_member_id; we map those to bioguide IDs with
    unitedstates/congress-legislators (current file, plus the historical file for anyone
    who has left). senate.gov sometimes rejects bare scripts, so common.http_get sends a
    normal browser User-Agent.
  - Before a session's first vote, senate.gov answers a request for its list with the PREVIOUS
    session's list, and a request for a vote that isn't there with a web page (both HTTP 200).
    So every answer is checked for the right Congress and session before it is used or cached.
  - A new senator can vote before their ID reaches congress-legislators. Such a vote is stored
    with the IDs it could not match (`unmatched`) and read again until all are known.

Writes: votes/senate-{congress}.json (shape in docs/DATA.md).
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime

import yaml

from common import congress_on, congress_years, eastern_now, http_get, load_pipeline_config, ordinal, wrap_up_congress
from fetchers.votestore import NotThisCongress, VoteStore, code_for, parse_bill_ref, party_breakdown, totals

NAME = "votes_senate"
MENU_URL = "https://www.senate.gov/legislative/LIS/roll_call_lists/vote_menu_{c}_{s}.xml"
VOTE_URL = "https://www.senate.gov/legislative/LIS/roll_call_votes/vote{c}{s}/vote_{c}_{s}_{n:05d}.xml"
CURRENT_YAML = "https://raw.githubusercontent.com/unitedstates/congress-legislators/main/legislators-current.yaml"
HISTORICAL_JSON = "https://raw.githubusercontent.com/unitedstates/congress-legislators/gh-pages/legislators-historical.json"
SOURCES = {
    "rollCalls": "https://www.senate.gov/legislative/votes_new.htm",
    "menu": "https://www.senate.gov/legislative/LIS/roll_call_lists/vote_menu_{congress}_{session}.xml",
    "xml": "https://www.senate.gov/legislative/LIS/roll_call_votes/vote{congress}{session}/vote_{congress}_{session}_{NNNNN}.xml",
    "idMap": "https://github.com/unitedstates/congress-legislators",
}


def _t(el: ET.Element | None, path: str) -> str | None:
    if el is None:
        return None
    f = el.find(path)
    if f is None or f.text is None:
        return None
    return " ".join(f.text.split()) or None


def check_session(root: ET.Element, congress: int, session: int) -> None:
    """Raise NotThisCongress unless the file says it is for this Congress and session."""
    got = (_t(root, "congress"), _t(root, "session"))
    if got != (str(congress), str(session)):
        raise NotThisCongress(f"senate.gov's file is for Congress {got[0]}, session {got[1]}")


def is_vote_file(body: bytes) -> bool:
    return b"<roll_call_vote" in body[:500]


def menu_numbers(body: bytes, congress: int, session: int) -> list[int]:
    """Vote numbers in a session's list; empty when senate.gov has no list for that session yet."""
    if not re.search(rb"<vote_summary", body[:500]):
        return []
    menu = ET.fromstring(body)
    try:
        check_session(menu, congress, session)
    except NotThisCongress:
        return []
    return sorted(int(n.text) for n in menu.iter("vote_number") if n.text and n.text.strip().isdigit())


class LisMap:
    """lis_member_id -> bioguide, loading the big historical file only when needed."""

    def __init__(self) -> None:
        body = http_get(CURRENT_YAML, cache_hours=20)
        data = yaml.load(body if isinstance(body, bytes) else body.content, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        self.map = {p["id"]["lis"]: p["id"]["bioguide"] for p in data if p.get("id", {}).get("lis")}
        self.loaded_historical = False

    def get(self, lis: str) -> str | None:
        if lis not in self.map and not self.loaded_historical:
            self.loaded_historical = True
            body = http_get(HISTORICAL_JSON, cache_hours=24 * 7)
            for p in json.loads(body if isinstance(body, bytes) else body.content):
                ids = p.get("id", {})
                if ids.get("lis") and ids.get("bioguide"):
                    self.map.setdefault(ids["lis"], ids["bioguide"])
        return self.map.get(lis)


def parse_senate_xml(body: bytes, congress: int, session: int, num: int, url: str, lis: LisMap,
                     warnings: list[str]) -> tuple[dict, dict, dict]:
    root = ET.fromstring(body)
    check_session(root, congress, session)
    raw_date = _t(root, "vote_date") or ""
    dt = datetime.strptime(raw_date.replace(",  ", ", "), "%B %d, %Y, %I:%M %p")
    doc = root.find("document")
    doc_type = _t(doc, "document_type") or ""
    doc_num = _t(doc, "document_number") or ""
    doc_name = _t(doc, "document_name")
    bill = parse_bill_ref(f"{doc_type}{doc_num}", congress)
    # An amendment vote names the bill it amends here instead.
    if bill is None:
        amend = root.find("amendment")
        bill = parse_bill_ref(_t(amend, "amendment_to_document_number"), congress)
    positions: dict[str, str] = {}
    info: dict[str, dict] = {}
    parties: dict[str, str] = {}
    unmatched: list[str] = []
    for m in root.iter("member"):
        lid = _t(m, "lis_member_id")
        if not lid:
            continue
        pid = lis.get(lid)
        if not pid:
            unmatched.append(lid)
            note = (f"No bioguide ID yet for senator {_t(m, 'member_full')} ({lid}); their votes are missing until the "
                    "public ID list has them.")
            if note not in warnings:
                warnings.append(note)
            continue
        positions[pid] = code_for(_t(m, "vote_cast"))
        parties[pid] = _t(m, "party") or "?"
        info[pid] = {"name": _t(m, "last_name"), "party": _t(m, "party"), "state": _t(m, "state"), "lis": lid}
    record = {
        "id": f"s{congress}-{session}-{num}",
        "session": session,
        "roll": num,
        "date": dt.date().isoformat(),
        "time": dt.strftime("%H:%M"),
        "question": _t(root, "question") or _t(root, "vote_question_text"),
        "type": _t(root, "majority_requirement"),     # e.g. "1/2", "3/5"
        "result": _t(root, "vote_result"),
        "description": _t(root, "vote_title") or _t(root, "vote_document_text"),
        "document": doc_name,
        "bill": bill,
        "totals": totals(positions),
        "byParty": party_breakdown(positions, parties),
        "source": url,
    }
    if unmatched:
        record["unmatched"] = unmatched
    return record, positions, info


def run() -> dict:
    warnings: list[str] = []
    now = eastern_now()
    lis = LisMap()
    ended = wrap_up_congress(now)
    if ended and VoteStore("senate", ended).votes:  # only finish a Congress we already follow
        update(ended, now, lis, warnings)
    return {"items": update(congress_on(now), now, lis, warnings), "warnings": warnings}


def update(congress: int, now: datetime, lis: LisMap, warnings: list[str]) -> int:
    """Fetch one Congress's new roll calls; returns how many are stored."""
    cfg = load_pipeline_config().get("votes", {})
    store = VoteStore("senate", congress)
    added = 0
    for session, year in enumerate(congress_years(congress), start=1):
        if year > now.year:
            break
        menu_url = MENU_URL.format(c=congress, s=session)
        resp = http_get(menu_url, allow_status=(404,))
        if resp.status_code == 404:  # type: ignore[union-attr]
            continue  # session has no votes yet
        for num in menu_numbers(resp.content, congress, session):  # type: ignore[union-attr]
            if (session, num) in store.have:
                continue
            url = VOTE_URL.format(c=congress, s=session, n=num)
            try:
                body = http_get(url, min_interval=0.3, cache_hours=float(cfg.get("xml_cache_hours", 8760)),
                                usable=is_vote_file)
                body = body if isinstance(body, bytes) else body.content
                record, positions, info = parse_senate_xml(body, congress, session, num, url, lis, warnings)
            except Exception as e:
                warnings.append(f"Senate vote {session}-{num}: {e}")
                continue
            for pid, i in info.items():
                store.member_column(pid, i)
            store.add(record, positions)
            added += 1
            if added % 100 == 0:
                print(f"    {added} Senate votes added", flush=True)
                store.save(SOURCES)
    store.save(SOURCES)
    print(f"    {ordinal(congress)} Congress: added {added} new Senate votes; {len(store.votes)} stored", flush=True)
    return len(store.votes)
