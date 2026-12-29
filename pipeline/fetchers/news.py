"""News links and footage links per person.

Source (free, no key): GDELT's downloadable files, read by fetchers/gdelt_files.py. GDELT allows any use
of its data with a citation and a link, which the site shows next to the stories.
A story belongs to a person when GDELT found their name in its text together with their kind of job
title (e.g. "Bernie Sanders" and "senator").

Everyone is checked every night, and stories are kept for `news.keep_days` (config/pipeline.yaml).
Google News links from before are dropped: its feed does not allow use on a public site.

Footage links (C-SPAN person page, C-SPAN video search, chamber floor video) need no
downloads and are rewritten for everyone every night.

Writes: news/{id}.json for every person in index.json (shape in docs/DATA.md).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

from common import DATA_DIR, load_pipeline_config, now_iso, read_json, write_json
from fetchers import gdelt_files
from fetchers.newsutil import gdelt_search_page, is_google_link, is_video, pick_items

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
        first = person.get("nickname") or gdelt_files.first_names(person)[-1]     # "Zachary (Zach)" -> "Zach"
        return f"{first} {person['last']}"
    name = re.sub(r",.*$", "", person.get("name") or "")                 # drop ", Jr." etc.
    return " ".join(w for w in name.split() if not re.fullmatch(r"[A-Z]\.", w))  # drop middle initials


def role_word(person: dict) -> str:
    """The job title used in the search link for visitors, e.g. Senator."""
    ch = person.get("chamber")
    if ch == "senate":
        return "Senator"
    role = person.get("role") or ""
    if ch == "house":
        return "(Representative OR Congressman OR Congresswoman)" if role == "Representative" else f'"{role}"'
    if role.startswith("Vice President"):
        return '"Vice President"'
    if role.startswith("President"):
        return "President"
    # Cabinet: the leading words of the title, e.g. "Secretary", "Attorney General", "Administrator".
    head = re.split(r"\s+of\s+|\s+for\s+", role)[0].replace("United States ", "").strip()
    return f'"{head}"' if " " in head else head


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
    cfg = load_pipeline_config().get("news") or {}
    people = gdelt_files.roster()
    if not people:
        raise RuntimeError("index.json is missing or empty; run the members step first.")

    keep_days = int(cfg.get("keep_days", 30))
    max_items = int(cfg.get("max_items_per_person", 80))
    sim = float(cfg.get("duplicate_title_similarity", 0.8))
    overrides = cfg.get("name_overrides") or {}
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=keep_days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    got = gdelt_files.load(people, cfg, keep_days, now)     # raises when GDELT is down: old files stay
    found: dict[str, list[dict]] = {}
    for s in got["stories"]:
        if s["date"] < cutoff:
            continue
        item = {"url": s["url"], "title": s["title"], "outlet": s["outlet"], "domain": s["domain"], "date": s["date"],
                "video": is_video(s["url"], s["title"]), "found": ["gdelt"]}
        for pid in s["people"]:
            found.setdefault(pid, []).append(item)

    with_stories = dropped = 0
    for p in people:
        pid = p["id"]
        name = news_name(p, overrides)
        old = (read_json(f"news/{pid}.json", default=None) or {}).get("items") or []
        kept = [i for i in old if (i.get("date") or "") >= cutoff and not is_google_link(i["url"])]
        dropped += sum(is_google_link(i["url"]) for i in old)
        items = pick_items(kept + found.get(pid, []), p.get("last") or name.split()[-1], max_items, sim)
        with_stories += bool(items)
        query = f'"{name}" {role_word(p)}'
        write_json(f"news/{pid}.json", {
            "id": pid,
            "name": p["name"],
            "generated": now_iso(),
            "windowDays": keep_days,
            "query": {"name": name, "words": query},
            "lastSearched": now_iso(),
            "sources": {"gdelt": gdelt_files.HOME, "gdeltSearch": gdelt_search_page(query, keep_days),
                        "config": CONFIG_URL},
            "footage": footage_for(p, name),
            "synopsis": f"ai/news/{pid}.json (written by the daily Claude task; absent until then)",
            "items": items,
        })

    # Remove files for people no longer listed.
    keep = {f"{p['id']}.json" for p in people} | {"bills.json"}
    for f in (DATA_DIR / "news").glob("*.json"):
        if f.name not in keep:
            f.unlink()

    if dropped:
        print(f"    removed {dropped} old Google News links", flush=True)
    print(f"    {with_stories} of {len(people)} people have stories", flush=True)
    return {"items": with_stories, "warnings": got["warnings"]}
