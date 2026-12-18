"""News links and footage links per person.

Sources (free, no key):
  - GDELT DOC 2.0 API (English articles, last few days)
  - Google News RSS search
Each person's search = quoted name + a role word (e.g. "Bernie Sanders" Senator).

GDELT asks for about one request every 5 seconds, so not everyone is searched every
night: people are split into `news.rotation_groups` groups (config/pipeline.yaml) and
one group is searched each night, plus everyone on config/watchlist.yaml.
Stories from earlier nights are kept for `keep_days`, so every file always holds the
last month.

A manual run can seed everyone at once: NEWS_SEARCH_EVERYONE=1 (searches everyone not
searched in the last 20 hours) and NEWS_MAX_MINUTES=90 to allow the time.

Footage links (C-SPAN person page, C-SPAN video search, chamber floor video) need no
downloads and are rewritten for everyone every night.

Writes: news/{id}.json for every person in index.json (shape in docs/DATA.md).
"""
from __future__ import annotations

import hashlib
import os
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

from common import DATA_DIR, load_config, load_pipeline_config, now_iso, read_json, write_json
from fetchers.newsutil import (SourceError, gdelt_query_url, gdelt_search, google_rss_url, google_search,
                               google_search_url, merge_items)

NAME = "news"
CONFIG_URL = "https://github.com/mattridenour56/politics-dashboard/blob/main/config/pipeline.yaml"

FLOOR_VIDEO = {
    "house": {"label": "House floor video (Office of the Clerk)", "url": "https://live.house.gov/"},
    "senate": {"label": "Senate floor video archive", "url": "https://www.senate.gov/floor/"},
}


def news_name(person: dict, overrides: dict) -> str:
    """The name as news usually prints it: nickname (or first name) + last name."""
    if person["id"] in overrides:
        return overrides[person["id"]]
    if person.get("last") and (person.get("nickname") or person.get("first")):
        return f"{person.get('nickname') or person['first']} {person['last']}"
    name = re.sub(r",.*$", "", person.get("name") or "")                 # drop ", Jr." etc.
    return " ".join(w for w in name.split() if not re.fullmatch(r"[A-Z]\.", w))  # drop middle initials


def role_words(person: dict) -> tuple[str, str]:
    """(GDELT role term, Google role term) for a person."""
    ch = person.get("chamber")
    if ch == "senate":
        return "Senator", "(Senator OR Sen.)"
    if ch == "house":
        if person.get("role") == "Representative":
            return "(Representative OR Congressman OR Congresswoman)", "(Rep. OR Representative OR Congressman OR Congresswoman)"
        return f'"{person.get("role")}"', f'"{person.get("role")}"'
    role = person.get("role") or ""
    if role.startswith("President"):
        return "President", "President"
    if role.startswith("Vice President"):
        return '"Vice President"', '"Vice President"'
    # Cabinet: the leading words of the title, e.g. "Secretary", "Attorney General", "Administrator".
    head = re.split(r"\s+of\s+|\s+for\s+", role)[0].replace("United States ", "").strip()
    return f'"{head}"' if " " in head else head, f'"{head}"' if " " in head else head


def queries_for(person: dict, overrides: dict) -> dict:
    name = news_name(person, overrides)
    g_role, n_role = role_words(person)
    return {"name": name, "gdelt": f'"{name}" {g_role} sourcelang:english', "google": f'"{name}" {n_role}'}


def rotation_group(pid: str, groups: int) -> int:
    return int(hashlib.sha1(pid.encode()).hexdigest(), 16) % max(1, groups)


def daily_ids(people: list[dict], details: dict[str, dict]) -> set[str]:
    try:
        wl = load_config("watchlist.yaml")
    except FileNotFoundError:
        wl = {}
    ids = {str(x) for x in (wl.get("people") or [])}
    for p in people:
        if wl.get("include_executive") and p.get("chamber") == "executive":
            ids.add(p["id"])
        if wl.get("include_leadership") and any(not l.get("end") for l in (details.get(p["id"], {}).get("leadership") or [])):
            ids.add(p["id"])
    return ids


def footage_for(person: dict, name: str) -> dict:
    cspan_id = (person.get("ids") or {}).get("cspan")
    ch = person.get("chamber")
    return {
        "cspanPerson": f"https://www.c-span.org/person/?{cspan_id}" if cspan_id else None,
        "cspanSearch": "https://www.c-span.org/search/?searchtype=Videos&query=" + quote_plus(name),
        "floorVideo": FLOOR_VIDEO.get(ch),
        "floorDays": None,
        "note": "Days this person spoke on the floor are not published in a free machine-readable form yet, "
                "so floorVideo links to the chamber's video archive and C-SPAN search finds their clips."
                if ch in ("house", "senate") else None,
    }


def run() -> dict:
    warnings: list[str] = []
    cfg = (load_pipeline_config().get("news") or {})
    index = read_json("index.json", default=None) or {}
    people = index.get("people") or []
    if not people:
        raise RuntimeError("index.json is missing or empty; run the members step first.")
    details = {p["id"]: (read_json(f"people/{p['id']}.json", default={}) or {}) for p in people}

    groups = int(cfg.get("rotation_groups", 3))
    today = datetime.now(timezone.utc).date()
    tonight = today.toordinal() % groups
    daily = daily_ids(people, details)
    search_days = int(cfg.get("search_days", 7))
    keep_days = int(cfg.get("keep_days", 30))
    max_items = int(cfg.get("max_items_per_person", 80))
    gap_g = float(cfg.get("gdelt_min_interval_seconds", 5.5))
    gap_n = float(cfg.get("google_min_interval_seconds", 3.0))
    max_rec = int(cfg.get("gdelt_max_records", 75))
    sim = float(cfg.get("duplicate_title_similarity", 0.8))
    deadline = time.time() + 60 * float(os.environ.get("NEWS_MAX_MINUTES") or cfg.get("max_minutes_per_run", 45))
    overrides = cfg.get("name_overrides") or {}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    if os.environ.get("NEWS_SEARCH_EVERYONE"):
        # One-off seeding (manual run): everyone not searched in the last 20 hours.
        recent = (datetime.now(timezone.utc) - timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
        due = [p for p in people
               if max(((read_json(f"news/{p['id']}.json", default=None) or {}).get("lastSearched") or {}).values(),
                      default="") < recent]
    else:
        due = [p for p in people if p["id"] in daily] + \
              [p for p in people if p["id"] not in daily and rotation_group(p["id"], groups) == tonight]
    due_ids = {p["id"] for p in due}
    searched = 0
    errors = {"gdelt": 0, "google": 0}
    ok = {"gdelt": 0, "google": 0}
    skipped = {"gdelt": 0, "google": 0}
    first_error: dict[str, str] = {}
    out_of_time = 0

    for p in people:
        pid = p["id"]
        person = {**p, **details.get(pid, {})}
        q = queries_for(person, overrides)
        old = read_json(f"news/{pid}.json", default=None) or {}
        items = [i for i in (old.get("items") or []) if (i.get("date") or "") >= cutoff]
        fetched = dict(old.get("lastSearched") or {})
        status = dict(old.get("lastStatus") or {})

        if pid in due_ids:
            if time.time() > deadline:
                out_of_time += 1
            else:
                searched += 1
                for src, fn in (("gdelt", lambda: gdelt_search(q["gdelt"], search_days, max_rec, gap_g)),
                                ("google", lambda: google_search(q["google"], search_days, gap_n))):
                    if errors[src] >= 5 and not ok[src]:
                        # The source failed for the first 5 people with no success: stop asking it tonight.
                        status[src] = "skipped: failing tonight"
                        skipped[src] += 1
                        continue
                    try:
                        items.extend(fn())
                        ok[src] += 1
                        fetched[src] = now_iso()
                        status[src] = "ok"
                    except (SourceError, RuntimeError) as e:
                        errors[src] += 1
                        first_error.setdefault(src, str(e)[:200])
                        status[src] = "error"

        items = merge_items(items, sim)[:max_items]
        write_json(f"news/{pid}.json", {
            "id": pid,
            "name": p["name"],
            "generated": now_iso() if pid in due_ids else (old.get("generated") or now_iso()),
            "windowDays": keep_days,
            "searchDays": search_days,
            "query": q,
            "lastSearched": fetched or None,
            "lastStatus": status or None,
            "nextSearch": "nightly" if pid in daily else f"every {groups} nights",
            "sources": {
                "gdelt": gdelt_query_url(q["gdelt"], search_days, max_rec, fmt="html"),
                "googleNews": google_search_url(q["google"]),
                "googleRss": google_rss_url(q["google"], search_days),
                "config": CONFIG_URL,
            },
            "footage": footage_for(person, q["name"]),
            "synopsis": "ai/news/{id}.json (written by the Phase 7 Claude task; absent until then)".replace("{id}", pid),
            "items": items,
        })

    # Remove files for people no longer listed.
    keep = {f"{p['id']}.json" for p in people} | {"bills.json"}
    for f in (DATA_DIR / "news").glob("*.json"):
        if f.name not in keep:
            f.unlink()

    for src, n in errors.items():
        if n:
            warnings.append(f"{src}: {n} searches failed and {skipped[src]} were skipped after that; first error: {first_error.get(src)}")
    if out_of_time:
        warnings.append(f"Ran out of time: {out_of_time} people due tonight were not searched (they keep older stories).")
    print(f"    searched {searched} people ({len(daily)} daily, group {tonight + 1} of {groups}); errors {errors}", flush=True)
    if searched and not ok["gdelt"] and not ok["google"]:
        raise RuntimeError(f"Every news search failed. GDELT: {first_error.get('gdelt')} | Google: {first_error.get('google')}")
    return {"items": searched, "warnings": warnings}
