"""Members fetcher: the real roster of Congress plus the President and cabinet.

Sources
  - unitedstates/congress-legislators (raw YAML on the main branch): people, terms,
    contact info, social accounts, district offices, committees and memberships.
  - Congress.gov API /member?currentMember=true (needs CONGRESS_API_KEY): cross-check
    only. Mismatches become warnings in meta.json; they never fail the run.
  - config/caucuses.yaml (hand/Claude-maintained) for caucus membership.
  - config/executive.yaml (hand/Claude-maintained) for the President and cabinet.

Writes (shapes in docs/DATA.md)
  - index.json          one compact row per person
  - people/{id}.json    full detail per person (stale files are removed)
  - groups.json         parties, caucuses, state delegations, committees
  - former.json         people this site used to list who have left Congress (so old links to
                        them, and to their promise reviews, still open)
"""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

import yaml

from common import (DATA_DIR, congress_on, congress_start, eastern_now, env_key, http_get, load_config, now_iso, ordinal,
                    read_json, write_json)

NAME = "members"

RAW = "https://raw.githubusercontent.com/unitedstates/congress-legislators/main/"
REPO_PAGE = "https://github.com/unitedstates/congress-legislators/blob/main/"
FILES = [
    "legislators-current.yaml",
    "legislators-social-media.yaml",
    "legislators-district-offices.yaml",
    "committees-current.yaml",
    "committee-membership-current.yaml",
]
PHOTO_URL = "https://unitedstates.github.io/images/congress/225x275/{}.jpg"
CONGRESS_API = "https://api.congress.gov/v3/member"

# Sanity floor: if the roster file parses to fewer people than this, something is
# broken upstream; fail instead of overwriting good data with a partial roster.
MIN_EXPECTED_MEMBERS = 500

# Sections of people/{id}.json written by later steps (meters, money).
LATER_SECTIONS = ("votes", "legislation", "previousCongress", "meters", "money")
# Fields of index.json rows written by later steps (money, weekly).
LATER_INDEX_FIELDS = ("money",)

# Facts, not tuning knobs: seats per state after the 2020 census (435 total).
HOUSE_SEATS = {
    "AL": 7, "AK": 1, "AZ": 9, "AR": 4, "CA": 52, "CO": 8, "CT": 5, "DE": 1, "FL": 28,
    "GA": 14, "HI": 2, "ID": 2, "IL": 17, "IN": 9, "IA": 4, "KS": 4, "KY": 6, "LA": 6,
    "ME": 2, "MD": 8, "MA": 9, "MI": 13, "MN": 8, "MS": 4, "MO": 8, "MT": 2, "NE": 3,
    "NV": 4, "NH": 2, "NJ": 12, "NM": 3, "NY": 26, "NC": 14, "ND": 1, "OH": 15, "OK": 5,
    "OR": 6, "PA": 17, "RI": 2, "SC": 7, "SD": 1, "TN": 9, "TX": 38, "UT": 4, "VT": 1,
    "VA": 11, "WA": 10, "WV": 2, "WI": 8, "WY": 1,
}
DELEGATE_AREAS = {"AS", "DC", "GU", "MP", "VI"}  # non-voting Delegates
RESIDENT_COMMISSIONER = {"PR"}
STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "AS": "American Samoa",
    "DC": "District of Columbia", "GU": "Guam", "MP": "Northern Mariana Islands",
    "PR": "Puerto Rico", "VI": "U.S. Virgin Islands",
}
PARTY_CODES = {"Democrat": "D", "Republican": "R", "Independent": "I"}
PARTY_NAMES = {"D": "Democrats", "R": "Republicans", "I": "Independents"}
SOCIAL_URLS = {
    "twitter": "https://x.com/{}",
    "facebook": "https://www.facebook.com/{}",
    "youtube": "https://www.youtube.com/{}",
    "youtube_id": "https://www.youtube.com/channel/{}",
    "instagram": "https://www.instagram.com/{}",
    "bluesky": "https://bsky.app/profile/{}",
    "threads": "https://www.threads.net/@{}",
    "tiktok": "https://www.tiktok.com/@{}",
    "rumble": "https://rumble.com/c/{}",
    "flickr": "https://www.flickr.com/photos/{}",
    "medium": "https://medium.com/@{}",
    "substack": "https://{}.substack.com",
    "linkedin": None,   # stored as varying paths; no safe URL pattern
    "mastodon": None,   # full handle like @user@server; built below
}


def _load_yaml(name: str) -> Any:
    body = http_get(RAW + name, cache_hours=6)
    raw = body if isinstance(body, bytes) else body.content
    return yaml.safe_load(raw)


def _party(full: str | None) -> str:
    return PARTY_CODES.get(full or "", "I")


def _role(term: dict) -> str:
    if term["type"] == "sen":
        return "Senator"
    if term["state"] in DELEGATE_AREAS:
        return "Delegate"
    if term["state"] in RESIDENT_COMMISSIONER:
        return "Resident Commissioner"
    return "Representative"


def _social(entry: dict | None) -> dict:
    if not entry:
        return {}
    out = {}
    for key, handle in (entry.get("social") or {}).items():
        if key.endswith("_id") and key != "youtube_id":
            continue  # numeric ids duplicate the handle
        handle = str(handle)
        tmpl = SOCIAL_URLS.get(key)
        url = tmpl.format(handle) if tmpl else None
        if key == "mastodon" and handle.count("@") == 2:
            user, server = handle.lstrip("@").split("@")
            url = f"https://{server}/@{user}"
        out[key] = {"handle": handle, "url": url}
    return out


def _committee_index(committees: list[dict]) -> dict[str, dict]:
    """thomas_id (and thomas_id+sub id) -> committee info."""
    idx: dict[str, dict] = {}
    for c in committees:
        cid = c["thomas_id"]
        idx[cid] = {"id": cid, "name": c["name"], "chamber": c["type"], "url": c.get("url"), "parent": None}
        for s in c.get("subcommittees") or []:
            sid = cid + s["thomas_id"]
            idx[sid] = {
                "id": sid,
                "name": s["name"],
                "chamber": c["type"],
                "url": c.get("url"),
                "parent": cid,
            }
    return idx


def _cross_check(current_ids: set[str], warnings: list[str]) -> None:
    key = env_key("CONGRESS_API_KEY")
    if not key:
        warnings.append("CONGRESS_API_KEY is not set: skipped the Congress.gov cross-check for vacancies and new members.")
        return
    api_members: dict[str, str] = {}
    offset = 0
    try:
        while True:
            resp = http_get(
                CONGRESS_API,
                params={"currentMember": "true", "limit": 250, "offset": offset, "format": "json", "api_key": key},
                min_interval=1.0,
            )
            data = resp.json()  # type: ignore[union-attr]
            batch = data.get("members") or []
            for m in batch:
                if m.get("bioguideId"):
                    api_members[m["bioguideId"]] = m.get("name") or m["bioguideId"]
            offset += len(batch)
            total = (data.get("pagination") or {}).get("count") or 0
            if not batch or offset >= total or offset > 2000:
                break
    except Exception as e:  # never fail the run over the cross-check
        warnings.append(f"Congress.gov cross-check failed, skipped: {e}")
        return
    if len(api_members) < MIN_EXPECTED_MEMBERS:
        warnings.append(f"Congress.gov returned only {len(api_members)} current members; cross-check skipped.")
        return
    for bid in sorted(set(api_members) - current_ids):
        warnings.append(f"Congress.gov lists {api_members[bid]} ({bid}) as a current member, but the roster YAML does not yet (new member?).")
    for bid in sorted(current_ids - set(api_members)):
        warnings.append(f"Roster YAML lists {bid} as current, but Congress.gov does not (left office / vacancy?).")


def roster_congress(legislators: list[dict]) -> int:
    """Which Congress the roster is for: the one most House terms in it began in.

    The volunteers who keep the roster may need a few days after January 3 to update it.
    """
    began = Counter(congress_on(str(p["terms"][-1]["start"])) for p in legislators if p["terms"][-1]["type"] == "rep")
    return began.most_common(1)[0][0]


def update_former(old: dict | None, previous_rows: list[dict], current_ids: set[str], today: str) -> dict:
    """former.json: add members who were in the last index but not in this one; drop anyone who came back."""
    people = {p["id"]: p for p in (old or {}).get("people") or [] if p["id"] not in current_ids}
    for r in previous_rows:
        if r.get("chamber") in ("house", "senate") and r["id"] not in current_ids and r["id"] not in people:
            people[r["id"]] = {k: r.get(k) for k in ("id", "name", "role", "party", "state", "district", "chamber", "photo")} \
                | {"lastSeen": today}
    return {
        "about": "Members of Congress this site used to list who are no longer in the roster. "
                 "lastSeen = the day the roster first came without them (they left on or before it).",
        "people": sorted(people.values(), key=lambda p: (p["name"], p["id"])),
    }


def run() -> dict:
    warnings: list[str] = []
    generated = now_iso()
    now = eastern_now()

    legislators = _load_yaml("legislators-current.yaml")
    social = {e["id"]["bioguide"]: e for e in _load_yaml("legislators-social-media.yaml")}
    offices = {e["id"]["bioguide"]: e.get("offices") or [] for e in _load_yaml("legislators-district-offices.yaml")}
    # Committee rosters are empty for some weeks after a new Congress begins.
    committees = _load_yaml("committees-current.yaml") or []
    membership = _load_yaml("committee-membership-current.yaml") or {}

    if len(legislators) < MIN_EXPECTED_MEMBERS:
        raise RuntimeError(f"Roster has only {len(legislators)} people (expected 500+); refusing to overwrite data.")

    congress = roster_congress(legislators)
    if congress < congress_on(now):
        warnings.append(f"The public roster still lists the {ordinal(congress)} Congress; members sworn in on "
                        f"{congress_start(congress_on(now))} appear when it is updated.")

    cidx = _committee_index(committees)
    # bioguide -> list of (committee key, member record)
    assignments: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for ckey, members in membership.items():
        if ckey not in cidx:
            warnings.append(f"Committee membership lists unknown committee {ckey}.")
            continue
        for m in members or []:
            if m.get("bioguide"):
                assignments[m["bioguide"]].append((ckey, m))

    caucus_cfg = (load_config("caucuses.yaml") or {}).get("caucuses") or []
    exec_cfg = load_config("executive.yaml") or {}

    current_ids = {p["id"]["bioguide"] for p in legislators}
    caucus_of: dict[str, list[str]] = defaultdict(list)
    for c in caucus_cfg:
        gone = []
        for bid in c.get("members") or []:
            if bid in current_ids:
                caucus_of[bid].append(c["id"])
            else:
                gone.append(bid)
        if gone:
            warnings.append(f"Caucus {c['id']}: {len(gone)} listed people are not current members; ignored ({', '.join(gone[:5])}"
                            + (", …)." if len(gone) > 5 else ")."))

    _cross_check(current_ids, warnings)

    roster_src = REPO_PAGE + "legislators-current.yaml"
    people: dict[str, dict] = {}
    index_rows: list[dict] = []

    for p in legislators:
        ids = p["id"]
        bid = ids["bioguide"]
        term = p["terms"][-1]
        party = _party(term.get("party"))
        chamber = "senate" if term["type"] == "sen" else "house"
        role = _role(term)
        name = p["name"].get("official_full") or f"{p['name']['first']} {p['name']['last']}"
        district = term.get("district") if chamber == "house" else None
        photo = PHOTO_URL.format(bid)

        # Committees, with subcommittees nested under their parent.
        comms: dict[str, dict] = {}
        subs: list[tuple[str, dict]] = []
        for ckey, m in assignments.get(bid, []):
            info = cidx[ckey]
            rec = {
                "id": ckey,
                "name": info["name"],
                "title": m.get("title"),       # Chair, Ranking Member, Vice Chair, ... or null
                "rank": m.get("rank"),
                "side": m.get("party"),        # majority | minority
            }
            if info["parent"]:
                subs.append((info["parent"], rec))
            else:
                comms[ckey] = {**rec, "chamber": info["chamber"], "url": info["url"], "subcommittees": []}
        for parent, rec in subs:
            if parent not in comms:  # on a subcommittee but not listed on the full committee
                pinfo = cidx[parent]
                comms[parent] = {
                    "id": parent, "name": pinfo["name"], "title": None, "rank": None, "side": rec["side"],
                    "chamber": pinfo["chamber"], "url": pinfo["url"], "subcommittees": [],
                }
            comms[parent]["subcommittees"].append(rec)

        district_offices = []
        for o in offices.get(bid, []):
            district_offices.append({
                k: o.get(k)
                for k in ("address", "suite", "building", "city", "state", "zip", "phone", "fax", "hours", "latitude", "longitude")
                if o.get(k) is not None
            })

        caucuses = sorted(caucus_of.get(bid, []))
        first_start = min(t["start"] for t in p["terms"])
        same_chamber_start = min(t["start"] for t in p["terms"] if t["type"] == term["type"])

        detail = {
            "id": bid,
            "generated": generated,
            "name": name,
            "first": p["name"].get("first"),
            "last": p["name"].get("last"),
            "nickname": p["name"].get("nickname"),
            "role": role,
            "chamber": chamber,
            "party": party,
            "partyFull": term.get("party"),
            "caucusWith": term.get("caucus"),     # e.g. independents who caucus with Democrats
            "state": term["state"],
            "stateName": STATE_NAMES.get(term["state"]),
            "district": district,
            "senateClass": term.get("class"),
            "stateRank": term.get("state_rank"),
            "gender": (p.get("bio") or {}).get("gender"),
            "birthday": (p.get("bio") or {}).get("birthday"),
            "photo": photo,
            "term": {"start": term["start"], "end": term["end"]},
            "servingSince": {"congress": first_start, "thisChamber": same_chamber_start},
            "leadership": [
                {"title": r.get("title"), "chamber": r.get("chamber"), "start": r.get("start"), "end": r.get("end")}
                for r in (p.get("leadership_roles") or [])
                if not r.get("end") or r["end"] >= generated[:10]
            ],
            # Their votes as Speaker are left out of attendance, also after they stop being Speaker.
            "speakerTerms": [
                {"start": str(r["start"]), "end": str(r["end"]) if r.get("end") else None}
                for r in (p.get("leadership_roles") or [])
                if (r.get("title") or "").strip().lower() == "speaker of the house" and r.get("start")
            ],
            "contact": {
                "office": term.get("office"),
                "address": term.get("address"),
                "phone": term.get("phone"),
                "website": term.get("url"),
                "contactForm": term.get("contact_form"),
                "rss": term.get("rss_url"),
            },
            "social": _social(social.get(bid)),
            "districtOffices": district_offices,
            "committees": sorted(comms.values(), key=lambda c: (c["chamber"], c["name"])),
            "caucuses": [
                {"id": c["id"], "name": c["name"], "source": c.get("source_url")}
                for c in caucus_cfg
                if c["id"] in caucuses
            ],
            "ids": {
                "bioguide": bid,
                "fec": ids.get("fec") or [],
                "govtrack": ids.get("govtrack"),
                "opensecrets": ids.get("opensecrets"),
                "votesmart": ids.get("votesmart"),
                "wikipedia": ids.get("wikipedia"),
                "ballotpedia": ids.get("ballotpedia"),
                "wikidata": ids.get("wikidata"),
                "lis": ids.get("lis"),
                "icpsr": ids.get("icpsr"),
                "cspan": ids.get("cspan"),
            },
            "links": {
                "congressGov": f"https://www.congress.gov/member/{bid}",
                "bioguide": f"https://bioguide.congress.gov/search/bio/{bid}",
                "govtrack": f"https://www.govtrack.us/congress/members/{ids['govtrack']}" if ids.get("govtrack") else None,
                "opensecrets": f"https://www.opensecrets.org/members-of-congress/summary?cid={ids['opensecrets']}" if ids.get("opensecrets") else None,
                "wikipedia": "https://en.wikipedia.org/wiki/" + ids["wikipedia"].replace(" ", "_") if ids.get("wikipedia") else None,
                "fec": [f"https://www.fec.gov/data/candidate/{f}/" for f in ids.get("fec") or []],
            },
            "sources": {
                "roster": roster_src,
                "social": REPO_PAGE + "legislators-social-media.yaml",
                "districtOffices": REPO_PAGE + "legislators-district-offices.yaml",
                "committees": REPO_PAGE + "committee-membership-current.yaml",
                "caucuses": "https://github.com/mattridenour56/politics-dashboard/blob/main/config/caucuses.yaml",
                "photo": photo,
            },
        }
        if not detail["contact"]["phone"]:
            warnings.append(f"{name} ({bid}) has no DC phone in the roster.")
        if not detail["contact"]["website"]:
            warnings.append(f"{name} ({bid}) has no website in the roster.")
        people[bid] = detail
        index_rows.append({
            "id": bid, "name": name, "role": role, "party": party, "state": term["state"],
            "district": district, "chamber": chamber, "photo": photo, "caucuses": caucuses,
        })

    # President, Vice President and cabinet from config/executive.yaml.
    exec_src = exec_cfg.get("source_url")
    for e in exec_cfg.get("people") or []:
        pid = e["id"]
        fr = e.get("federal_register_agency")
        frp = e.get("federal_register_president")
        people[pid] = {
            "id": pid,
            "generated": generated,
            "name": e["name"],
            "role": e["title"],
            "chamber": "executive",
            "party": e.get("party"),   # set for President/VP only in executive.yaml
            "state": None,
            "district": None,
            "photo": None,     # the site shows a neutral placeholder
            "department": e.get("department"),
            "term": {"start": e.get("start_date"), "end": None},
            "contact": {"website": e.get("official_page"), "phone": None, "rss": e.get("press_rss")},
            "federalRegister": {
                "agency": fr,
                "agencyUrl": f"https://www.federalregister.gov/agencies/{fr}" if fr else None,
                "president": frp,
                "presidentUrl": f"https://www.federalregister.gov/presidential-documents/executive-orders/{frp}" if frp else None,
            },
            "verify": bool(e.get("verify")),
            "verifyNote": e.get("verify_note"),
            "notes": ["Office phone numbers for executive officials are not collected yet."],
            "committees": [],
            "caucuses": [],
            "sources": {
                "roster": exec_src,
                "config": "https://github.com/mattridenour56/politics-dashboard/blob/main/config/executive.yaml",
                "checked": exec_cfg.get("checked"),
            },
        }
        index_rows.append({
            "id": pid, "name": e["name"], "role": e["title"], "party": people[pid]["party"], "state": None,
            "district": None, "chamber": "executive", "photo": None, "caucuses": [],
        })

    # Vacancies: compare seats held with seats that exist.
    house = [r for r in index_rows if r["chamber"] == "house"]
    for st, seats in HOUSE_SEATS.items():
        held = {r["district"] for r in house if r["state"] == st}
        expected = {0} if seats == 1 else set(range(1, seats + 1))
        for d in sorted(expected - held):
            warnings.append(f"Vacant House seat: {st}-{'AL' if d == 0 else d}.")
    for area in sorted(DELEGATE_AREAS | RESIDENT_COMMISSIONER):
        if not any(r["state"] == area for r in house):
            warnings.append(f"Vacant non-voting seat: {area}.")
    senate = [r for r in index_rows if r["chamber"] == "senate"]
    for st in HOUSE_SEATS:
        n = sum(1 for r in senate if r["state"] == st)
        if n != 2:
            warnings.append(f"{STATE_NAMES[st]} has {n} senators listed (2 expected).")

    order = {"executive": 0, "senate": 1, "house": 2}
    index_rows.sort(key=lambda r: (order[r["chamber"]], r["state"] or "", r["district"] or 0, r["name"]))
    # Executive keeps the order from executive.yaml (President first).
    exec_order = {e["id"]: i for i, e in enumerate(exec_cfg.get("people") or [])}
    index_rows.sort(key=lambda r: (order[r["chamber"]], exec_order.get(r["id"], 0)))

    # Keep index fields that later steps add (money is weekly, so it must survive nightly runs).
    prev_people = (read_json("index.json", default={}) or {}).get("people", [])
    prev_rows = {r["id"]: r for r in prev_people}
    for r in index_rows:
        for key in LATER_INDEX_FIELDS:
            if key in prev_rows.get(r["id"], {}):
                r[key] = prev_rows[r["id"]][key]
    write_json("index.json", {"generated": generated, "congress": congress, "people": index_rows}, compact=True)
    write_json("former.json", update_former(read_json("former.json", default=None), prev_people, set(people), now.date().isoformat()))

    # people/{id}.json, removing files for people no longer listed.
    people_dir = DATA_DIR / "people"
    people_dir.mkdir(parents=True, exist_ok=True)
    for pid, d in people.items():
        # Keep sections that later steps add (votes, bills, meters) so running
        # `--only members` doesn't blank them until those steps run again.
        prev = read_json(f"people/{pid}.json", default=None) or {}
        for key in LATER_SECTIONS:
            if key in prev:
                d[key] = prev[key]
        write_json(f"people/{pid}.json", d)
    for f in people_dir.glob("*.json"):
        if f.stem not in people:
            f.unlink()

    # groups.json
    by_party: dict[str, list[str]] = defaultdict(list)
    by_state: dict[str, dict[str, list[str]]] = defaultdict(lambda: {"senate": [], "house": []})
    for r in index_rows:
        if r["chamber"] == "executive":
            continue
        by_party[r["party"]].append(r["id"])
        by_state[r["state"]][r["chamber"]].append(r["id"])

    committee_groups = []
    for c in committees:
        cid = c["thomas_id"]
        members = membership.get(cid) or []
        committee_groups.append({
            "id": cid,
            "name": c["name"],
            "chamber": c["type"],
            "url": c.get("url"),
            "members": [m["bioguide"] for m in members if m.get("bioguide") in people],
            "leaders": [{"id": m["bioguide"], "title": m["title"]} for m in members if m.get("title") and m.get("bioguide") in people],
            "subcommittees": [
                {
                    "id": cid + s["thomas_id"],
                    "name": s["name"],
                    "members": [m["bioguide"] for m in membership.get(cid + s["thomas_id"]) or [] if m.get("bioguide") in people],
                    "leaders": [
                        {"id": m["bioguide"], "title": m["title"]}
                        for m in membership.get(cid + s["thomas_id"]) or []
                        if m.get("title") and m.get("bioguide") in people
                    ],
                }
                for s in c.get("subcommittees") or []
            ],
        })

    groups = {
        "generated": generated,
        "sources": {
            "roster": roster_src,
            "committees": REPO_PAGE + "committee-membership-current.yaml",
            "caucuses": "https://github.com/mattridenour56/politics-dashboard/blob/main/config/caucuses.yaml",
        },
        "parties": [{"id": k, "name": PARTY_NAMES[k], "members": v} for k, v in sorted(by_party.items())],
        "caucuses": [
            {
                "id": c["id"], "name": c["name"], "kind": c.get("kind"), "chamber": c.get("chamber"),
                "lean": c.get("lean"), "source": c.get("source_url"), "asOf": c.get("as_of"),
                "members": [b for b in c.get("members") or [] if b in current_ids],
            }
            for c in caucus_cfg
        ],
        "states": [
            {"id": st, "name": STATE_NAMES.get(st), **by_state[st]}
            for st in sorted(by_state)
        ],
        "committees": committee_groups,
        "executive": [r["id"] for r in index_rows if r["chamber"] == "executive"],
    }
    write_json("groups.json", groups, compact=True)

    counts = defaultdict(int)
    for r in index_rows:
        counts[r["chamber"]] += 1
    print(f"    house={counts['house']} senate={counts['senate']} executive={counts['executive']}")
    return {"items": len(index_rows), "warnings": warnings}
