""""In DC today": is each chamber in session today, and did each member vote today.

Run after votes_house and votes_senate (they add today's roll calls). The light
.github/workflows/today.yml runs just those three steps at about noon, 4 PM and 8 PM Eastern.

  House in session : today's floor log https://clerk.house.gov/floor/{YYYYMMDD}.xml exists and
                     lists at least one floor action.
  Senate in session: any Senate roll call today, OR today's date appears on the Senate floor
                     activity page https://www.senate.gov/legislative/floor_activity_pail.htm
                     (it also lists the day's scheduled convening time).
  votedToday       : true if the member cast any vote (Yea/Nay/Present) in today's roll calls,
                     false if votes were held but they missed all of them, null if their chamber
                     held no roll calls today.

"Today" is the calendar date in Washington, DC (Eastern time).
Writes: today.json (shape in docs/DATA.md).
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

from common import congress_for, eastern_now, http_get, now_iso, read_json, write_json

NAME = "today"
HOUSE_FLOOR = "https://clerk.house.gov/floor/{ymd}.xml"
SENATE_FLOOR = "https://www.senate.gov/legislative/floor_activity_pail.htm"


def house_status(ymd: str) -> dict:
    url = HOUSE_FLOOR.format(ymd=ymd)
    resp = http_get(url, allow_status=(404,), retries=3)
    if resp.status_code == 404:  # type: ignore[union-attr]
        return {"inSession": False, "note": "No House floor log for today.", "source": url}
    root = ET.fromstring(resp.content)  # type: ignore[union-attr]
    actions = list(root.iter("floor_action"))
    finished = root.find(".//legislative_day_finished")
    note = f"{len(actions)} floor actions logged."
    if finished is not None and (finished.text or "").strip().lower() == "yes":
        note += " The House has adjourned for the day."
    return {"inSession": bool(actions), "floorActions": len(actions), "note": note, "source": url}


def senate_page_status(now) -> dict:
    """Look for today's date heading on the Senate floor activity page."""
    resp = http_get(SENATE_FLOOR, retries=3)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", resp.content.decode("utf-8", "replace")))  # type: ignore[union-attr]
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    wanted = {f"{now:%A}, {now:%b} {now.day}, {now.year}".lower(), f"{now:%A}, {now:%B} {now.day}, {now.year}".lower()}
    for i, line in enumerate(lines):
        if line.lower() in wanted:
            note = lines[i + 1] if i + 1 < len(lines) else ""
            return {"listed": True, "note": note[:200], "proForma": "pro forma" in note.lower()}
    return {"listed": False, "note": "Today's date is not on the Senate floor activity page.", "proForma": False}


def run() -> dict:
    warnings: list[str] = []
    now = eastern_now()
    day = now.date().isoformat()
    congress = congress_for(now.year, now.month, now.day)
    chambers: dict[str, dict] = {}

    try:
        chambers["house"] = house_status(now.strftime("%Y%m%d"))
    except Exception as e:
        warnings.append(f"House floor log failed: {e}")
        chambers["house"] = {"inSession": None, "note": "Could not read the House floor log.", "source": HOUSE_FLOOR.format(ymd=now.strftime('%Y%m%d'))}

    try:
        sp = senate_page_status(now)
    except Exception as e:
        warnings.append(f"Senate floor page failed: {e}")
        sp = None

    members: dict[str, bool | None] = {}
    index = read_json("index.json", default={}) or {}
    for ch in ("house", "senate"):
        data = read_json(f"votes/{ch}-{congress}.json", default=None) or {}
        todays = [v for v in data.get("votes") or [] if v.get("date") == day]
        info = chambers.setdefault(ch, {})
        info["votesToday"] = len(todays)
        info["rollCalls"] = [{"id": v["id"], "time": v.get("time"), "question": v.get("question"),
                              "bill": (v.get("bill") or {}).get("label"), "result": v.get("result"),
                              "source": v.get("source")} for v in todays]
        if ch == "senate":
            listed = bool(sp and sp["listed"])
            info["inSession"] = True if todays or listed else (False if sp is not None else None)
            info["note"] = (sp or {}).get("note") or ("Senate roll calls held today." if todays else None)
            info["proForma"] = bool(sp and sp.get("proForma"))
            info["source"] = SENATE_FLOOR
        elif todays and not info.get("inSession"):
            info["inSession"] = True  # a roll call today means the House met
        col = {m["id"]: i for i, m in enumerate(data.get("members") or [])}
        for p in index.get("people", []):
            if p["chamber"] != ch:
                continue
            if not todays or p["id"] not in col:
                members[p["id"]] = None
                continue
            i = col[p["id"]]
            codes = [v["positions"][i] if i < len(v["positions"]) else "." for v in todays]
            if all(c == "." for c in codes):
                members[p["id"]] = None  # not yet a member when today's votes were held
            else:
                members[p["id"]] = any(c in ("Y", "N", "P", "O") for c in codes)

    write_json("today.json", {
        "generated": now_iso(),
        "date": day,
        "timezone": "America/New_York",
        "chambers": chambers,
        "members": members,
    }, compact=True)
    voted = sum(1 for v in members.values() if v)
    print(f"    {day}: House in session={chambers['house'].get('inSession')} votes={chambers['house']['votesToday']}; "
          f"Senate in session={chambers['senate'].get('inSession')} votes={chambers['senate']['votesToday']}; {voted} members voted", flush=True)
    return {"items": len(members), "warnings": warnings}
