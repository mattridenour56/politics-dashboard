"""Shared storage for roll-call votes (used by votes_house and votes_senate; not a fetcher itself).

File: site/public/data/votes/{chamber}-{congress}.json (shape in docs/DATA.md)
  - `members`: list of people who appear in any vote; their position in this list is
    their column in every vote's `positions` string.
  - `votes`: one record per roll call, oldest first, each with a `positions` string:
    one character per member column (codes in POSITION_CODES).
"""
from __future__ import annotations

import re
from typing import Any

from common import now_iso, ordinal, read_json, write_json_records


class NotThisCongress(ValueError):
    """The official site answered with another Congress's (or no) vote data."""

POSITION_CODES = {
    "Y": "Yea / Aye / Guilty",
    "N": "Nay / No / Not Guilty",
    "P": "Present",
    "V": "Not Voting",
    "O": "Other answer (e.g. a name in a Speaker election)",
    ".": "Not a member when this vote was held",
}

_YES = {"yea", "aye", "yes", "guilty"}
_NO = {"nay", "no", "not guilty"}

BILL_TYPES = {
    "HR": "house-bill", "S": "senate-bill",
    "HRES": "house-resolution", "SRES": "senate-resolution",
    "HJRES": "house-joint-resolution", "SJRES": "senate-joint-resolution",
    "HCONRES": "house-concurrent-resolution", "SCONRES": "senate-concurrent-resolution",
}
BILL_LABELS = {
    "HR": "H.R.", "S": "S.", "HRES": "H.Res.", "SRES": "S.Res.", "HJRES": "H.J.Res.",
    "SJRES": "S.J.Res.", "HCONRES": "H.Con.Res.", "SCONRES": "S.Con.Res.",
}


def code_for(answer: str | None) -> str:
    a = (answer or "").strip().lower()
    if a in _YES:
        return "Y"
    if a in _NO:
        return "N"
    if a == "present":
        return "P"
    if a in ("not voting", ""):
        return "V"
    return "O"


def bill_id(bill_type: str, number: str | int, congress: int) -> str:
    return f"{bill_type.lower()}{number}-{congress}"


def bill_url(bill_type: str, number: str | int, congress: int) -> str:
    return f"https://www.congress.gov/bill/{ordinal(congress)}-congress/{BILL_TYPES[bill_type.upper()]}/{number}"


def parse_bill_ref(text: str | None, congress: int) -> dict | None:
    """'H R 1234', 'H.R. 1234', 'S.J.Res. 7', 'HRES 5' -> {id, type, number, label, url}; else None."""
    if not text:
        return None
    t = re.sub(r"[\s.]", "", text).upper()
    m = re.fullmatch(r"(HR|HRES|HJRES|HCONRES|S|SRES|SJRES|SCONRES)(\d+)", t)
    if not m:
        return None
    typ, num = m.group(1), m.group(2)
    return {
        "id": bill_id(typ, num, congress),
        "label": f"{BILL_LABELS[typ]} {num}",
        "url": bill_url(typ, num, congress),
    }


class VoteStore:
    def __init__(self, chamber: str, congress: int):
        self.chamber = chamber
        self.congress = congress
        self.path = f"votes/{chamber}-{congress}.json"
        data = read_json(self.path, default=None) or {}
        self.members: list[dict] = data.get("members") or []
        self.votes: list[dict] = data.get("votes") or []
        self.col = {m["id"]: i for i, m in enumerate(self.members)}
        # A vote with `unmatched` members (a new senator not in the ID list yet) is fetched again.
        self.have = {(v["session"], v["roll"]) for v in self.votes if not v.get("unmatched")}

    def last_roll(self, session: int) -> int:
        return max((v["roll"] for v in self.votes if v["session"] == session), default=0)

    def member_column(self, pid: str, info: dict) -> int:
        """Column for a member; adds them (and refreshes name/party/state) as needed."""
        if pid not in self.col:
            self.col[pid] = len(self.members)
            self.members.append({"id": pid, **info})
        else:
            self.members[self.col[pid]].update({k: v for k, v in info.items() if v})
        return self.col[pid]

    def add(self, record: dict, positions: dict[str, str]) -> None:
        """record: vote fields; positions: member id -> code (Y/N/P/V/O)."""
        cols = {self.col[pid]: c for pid, c in positions.items()}
        width = max(cols, default=-1) + 1
        record["positions"] = "".join(cols.get(i, ".") for i in range(width))
        self.votes = [v for v in self.votes if (v["session"], v["roll"]) != (record["session"], record["roll"])]
        self.votes.append(record)
        if not record.get("unmatched"):
            self.have.add((record["session"], record["roll"]))

    def save(self, sources: dict[str, str]) -> None:
        self.votes.sort(key=lambda v: (v["session"], v["roll"]))
        head = {
            "generated": now_iso(),
            "chamber": self.chamber,
            "congress": self.congress,
            "sources": sources,
            "codes": POSITION_CODES,
            "members": self.members,
        }
        # members on one line each too, so they diff nicely; votes one per line.
        write_json_records(self.path, head, "votes", self.votes)


def party_breakdown(positions: dict[str, str], parties: dict[str, str]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for pid, code in positions.items():
        p = parties.get(pid) or "?"
        b = out.setdefault(p, {"yea": 0, "nay": 0, "present": 0, "notVoting": 0, "other": 0})
        key = {"Y": "yea", "N": "nay", "P": "present", "V": "notVoting"}.get(code, "other")
        b[key] += 1
    return out


def totals(positions: dict[str, str]) -> dict[str, int]:
    t = {"yea": 0, "nay": 0, "present": 0, "notVoting": 0, "other": 0}
    for code in positions.values():
        t[{"Y": "yea", "N": "nay", "P": "present", "V": "notVoting"}.get(code, "other")] += 1
    return t
