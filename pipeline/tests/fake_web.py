"""A made-up Congress and made-up official sites, for tests only. Nothing here is real data.

FakeWeb stands in for requests.get, so the fetchers run unchanged (retries, cache and all).
"""
from __future__ import annotations

import json
from datetime import datetime

import requests

RAW = "https://raw.githubusercontent.com/unitedstates/congress-legislators/"
CLERK_PLACEHOLDER = b'<xml>Error sanitizing file "rollNNN.xml". Please try again.</xml>'
SENATE_NOT_FOUND = b"<!DOCTYPE html><html><body>The requested vote is not available.</body></html>"


def person(pid: str, kind: str, state: str, party: str, start: str, district: int | None = None, lis: str | None = None) -> dict:
    term = {"type": kind, "start": start, "end": f"{int(start[:4]) + (6 if kind == 'sen' else 2)}-01-03", "state": state,
            "party": {"D": "Democrat", "R": "Republican"}[party], "phone": "202-555-0100", "url": "https://example.test/"}
    if kind == "rep":
        term["district"] = district
    else:
        term["class"] = 1
    ids = {"bioguide": pid, **({"lis": lis} if lis else {})}
    return {"id": ids, "name": {"first": "Test", "last": pid, "official_full": f"Test {pid}"}, "terms": [term]}


def roster(start: str = "2025-01-03") -> list[dict]:
    """435 House members (H...) and 100 senators (S...); R and D take turns, one extra R in the House."""
    from fetchers.members import HOUSE_SEATS
    reps, sens = [], []
    for st, seats in HOUSE_SEATS.items():
        for d in ([0] if seats == 1 else range(1, seats + 1)):
            n = len(reps) + 1
            reps.append(person(f"H{n:06d}", "rep", st, "RD"[n % 2 == 0], start, d))
        for _ in range(2):
            n = len(sens) + 1
            sens.append(person(f"S{n:06d}", "sen", st, "R" if n <= 53 else "D", "2023-01-03", lis=f"S{n:03d}"))
    return reps + sens


def house_xml(congress: int, day: str, answers: dict[str, tuple[str, str]], legis: str = "H R 1") -> bytes:
    when = datetime.strptime(day, "%Y-%m-%d").strftime("%d-%b-%Y")
    rows = "".join(f'<recorded-vote><legislator name-id="{p}" party="{party}" state="XX">{p}</legislator><vote>{a}</vote></recorded-vote>'
                   for p, (party, a) in answers.items())
    return (f"<rollcall-vote><vote-metadata><congress>{congress}</congress><legis-num>{legis}</legis-num>"
            f"<vote-question>On Passage</vote-question><vote-type>YEA-AND-NAY</vote-type><vote-result>Passed</vote-result>"
            f'<action-date>{when}</action-date><action-time time-etz="12:00">12:00 PM</action-time><vote-desc>A made-up bill</vote-desc>'
            f"</vote-metadata><vote-data>{rows}</vote-data></rollcall-vote>").encode()


def senate_menu(congress: int, session: int, n: int) -> bytes:
    votes = "".join(f"<vote><vote_number>{i:05d}</vote_number></vote>" for i in range(n, 0, -1))
    return (f'<?xml version="1.0"?><vote_summary><congress>{congress}</congress><session>{session}</session>'
            f"<votes>{votes}</votes></vote_summary>").encode()


def senate_xml(congress: int, session: int, day: str, answers: dict[str, tuple[str, str]]) -> bytes:
    when = datetime.strptime(day, "%Y-%m-%d").strftime("%B %d, %Y") + ", 02:00 PM"
    rows = "".join(f"<member><member_full>{lis}</member_full><last_name>{lis}</last_name><party>{party}</party><state>XX</state>"
                   f"<vote_cast>{a}</vote_cast><lis_member_id>{lis}</lis_member_id></member>" for lis, (party, a) in answers.items())
    return (f'<?xml version="1.0"?><roll_call_vote><congress>{congress}</congress><session>{session}</session>'
            f"<vote_date>{when}</vote_date><question>On the Motion</question><vote_result>Agreed to</vote_result>"
            f"<document><document_type>S.</document_type><document_number>1</document_number></document>"
            f"<members>{rows}</members></roll_call_vote>").encode()


def bill(congress: int, typ: str, number: int, title: str, sponsor: tuple[str, str], cosponsors=(), action="Referred to committee.",
         day="2026-06-01", law: str | None = None) -> dict:
    return {"congress": congress, "type": typ, "number": str(number), "title": title, "introducedDate": day, "updateDate": day,
            "latestAction": {"actionDate": day, "text": action}, "sponsors": [{"bioguideId": sponsor[0], "party": sponsor[1]}],
            "cosponsors": {"count": len(cosponsors)}, "_cos": [{"bioguideId": i, "party": p} for i, p in cosponsors],
            **({"laws": [{"number": law}]} if law else {})}


class FakeWeb:
    def __init__(self) -> None:
        self.roster: list[dict] = []
        self.committees: list[dict] = []
        self.membership: dict = {}
        self.house: dict[tuple[int, int], bytes] = {}            # (year, roll) -> xml
        self.senate: dict[tuple[int, int], dict[int, bytes]] = {}  # (congress, session) -> number -> xml
        self.bills: dict[int, dict[tuple[str, int], dict]] = {}   # no key = Congress.gov answers 404
        self.asked: list[str] = []

    def add_bill(self, b: dict) -> None:
        self.bills.setdefault(b["congress"], {})[(b["type"], int(b["number"]))] = b

    # ---- requests.get
    def get(self, url, params=None, timeout=None, headers=None):
        self.asked.append(url)
        resp = requests.Response()
        resp.url = url
        body = self._body(url, dict(params or {}))
        resp.status_code, resp._content = (404, b"not found") if body is None else (200, body)
        return resp

    def _body(self, url: str, params: dict) -> bytes | None:
        dump = lambda o: json.dumps(o).encode()  # noqa: E731  (JSON is also valid YAML)
        if url.startswith(RAW):
            name = url.rsplit("/", 1)[-1]
            return dump({"legislators-current.yaml": self.roster, "committees-current.yaml": self.committees,
                         "committee-membership-current.yaml": self.membership}.get(name, []))
        if url.startswith("https://clerk.house.gov/evs/"):
            year, name = url.split("/")[-2:]
            return self.house.get((int(year), int(name[4:-4])), CLERK_PLACEHOLDER)
        if "vote_menu_" in url:
            c, s = (int(x) for x in url[:-4].split("_")[-2:])
            if (c, s) not in self.senate:   # what senate.gov really does before a session's first vote
                c, s = max(k for k in self.senate if k < (c, s))
            return senate_menu(c, s, len(self.senate[(c, s)]))
        if "/roll_call_votes/" in url:
            c, s, n = (int(x) for x in url[:-4].split("_")[-3:])
            return self.senate.get((c, s), {}).get(n, SENATE_NOT_FOUND)
        if url.startswith("https://api.congress.gov/v3/"):
            out = self._api(url.split("/v3/")[1].split("/"), params)
            return None if out is None else dump(out)
        if url.startswith("https://clerk.house.gov/floor/"):
            return None
        if url.startswith("https://www.senate.gov/legislative/floor_activity"):
            return b"<html><body>No activity</body></html>"
        raise AssertionError(f"unexpected request: {url}")

    def _api(self, path: list[str], params: dict) -> dict | None:
        clean = lambda b: {k: v for k, v in b.items() if k not in ("_cos", "sponsors", "cosponsors")}  # noqa: E731
        if path == ["member"]:
            rows = [{"bioguideId": p["id"]["bioguide"], "name": p["name"]["official_full"]} for p in self.roster]
            at = int(params.get("offset", 0))
            return {"members": rows[at:at + 250], "pagination": {"count": len(rows)}}
        if path[0] == "member":
            own = path[2] == "sponsored-legislation"
            mine = [clean(b) for c in self.bills.values() for b in c.values()
                    if (path[1] == b["sponsors"][0]["bioguideId"] if own else path[1] in {x["bioguideId"] for x in b["_cos"]})]
            return {"sponsoredLegislation" if own else "cosponsoredLegislation": mine}
        c = int(path[1])
        if c not in self.bills:
            return None
        if path[0] == "law":
            return {"bills": [clean(b) for b in self.bills[c].values() if b.get("laws")]}
        if len(path) == 2:
            since = (params.get("fromDateTime") or "")[:10]
            return {"bills": [clean(b) for b in self.bills[c].values() if b["updateDate"] >= since]}
        b = self.bills[c].get((path[2].upper(), int(path[3])))
        if b is None:
            return None
        return {"cosponsors": b["_cos"]} if len(path) == 5 else {"bill": {k: v for k, v in b.items() if k != "_cos"}}
