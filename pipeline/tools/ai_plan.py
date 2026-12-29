"""Work lists and look-ups for the Claude scheduled tasks (docs/tasks/*.md).

The tasks do the reading and writing; this script does the counting, so every run
picks people the same way and never has to do date math by hand. It only READS data
(except `log`, which appends to ai/runlog.json, and `wayback`, which asks the
Wayback Machine). All output is JSON on stdout.

Usage (from the repo root):
    python pipeline/tools/ai_plan.py promises [--date YYYY-MM-DD]
        Today's promise-review list: the rotation slice plus overdue watchlist people.
    python pipeline/tools/ai_plan.py news [--date YYYY-MM-DD]
        Who needs a news synopsis today, with the stories to read for each.
    python pipeline/tools/ai_plan.py activity ID --since YYYY-MM-DD [--until YYYY-MM-DD] [--match "word,word"]
        One member's bills, votes and news in a period (input for a promise progress entry).
        --match keeps only items whose title/description contains one of the words.
    python pipeline/tools/ai_plan.py wayback URL [--from YYYYMMDD] [--to YYYYMMDD] [--limit N]
        Wayback Machine snapshots of a page (CDX API), newest first. A URL ending in /*
        (e.g. "example.com/*") lists the site's different archived pages instead.
    python pipeline/tools/ai_plan.py issues --month YYYY-MM
        Bills and roll calls on each tracked issue with activity in that month, and what
        ai/issue_map.json already maps (input for the monthly issue map).
    python pipeline/tools/ai_plan.py today
        Inputs for the home-page "Today in Congress" summary.
    python pipeline/tools/ai_plan.py log --task TASK --people ID,ID --problem "text" [--count key=N]
        Append one run to site/public/data/ai/runlog.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import (CONFIG_DIR, congress_on, eastern_now, http_get, load_config, load_pipeline_config,  # noqa: E402
                    now_iso, read_json, write_json)

TASKS = ("daily-news", "promise-rotation", "monthly-issues", "hand-test")


def out(obj) -> None:
    json.dump(obj, sys.stdout, ensure_ascii=False, indent=1)
    sys.stdout.write("\n")


def today_eastern() -> date:
    return eastern_now().date()


def parse_day(s: str | None) -> date:
    return date.fromisoformat(s) if s else today_eastern()


def ai_cfg() -> dict:
    return load_pipeline_config().get("ai") or {}


def congress_people() -> list[dict]:
    return [p for p in (read_json("index.json") or {}).get("people", []) if p.get("chamber") in ("house", "senate")]


def watchlist_ids(people: list[dict]) -> set[str]:
    """Same rule as the news step: config/watchlist.yaml people + leadership (+ executive)."""
    try:
        wl = load_config("watchlist.yaml")
    except FileNotFoundError:
        return set()
    ids = {str(x) for x in (wl.get("people") or [])}
    if wl.get("include_leadership"):
        for p in people:
            f = read_json(f"people/{p['id']}.json", default={}) or {}
            if any(not l.get("end") for l in f.get("leadership") or []):
                ids.add(p["id"])
    if wl.get("include_executive"):
        ids |= {p["id"] for p in (read_json("index.json") or {}).get("people", []) if p.get("chamber") == "executive"}
    return ids


# --------------------------------------------------------------------------- promises

def rotation_day(day: date, rot: dict) -> int:
    n = int(rot.get("cycle_days") or 28)
    start = date.fromisoformat(str(rot.get("start")))
    return (day - start).days % n + 1


def fallback_day(pid: str, n: int) -> int:
    return int(hashlib.sha1(pid.encode()).hexdigest(), 16) % n + 1


def promise_plan(day: date) -> dict:
    cfg = ai_cfg().get("promises") or {}
    rot = load_config("promise_rotation.yaml")
    n = int(rot.get("cycle_days") or 28)
    today_n = rotation_day(day, rot)
    people = congress_people()
    by_id = {p["id"]: p for p in people}
    assigned = {str(pid): int(d) for d, ids in (rot.get("days") or {}).items() for pid in ids or []}
    unassigned = [pid for pid in by_id if pid not in assigned]
    for pid in unassigned:
        assigned[pid] = fallback_day(pid, n)

    def last_review(pid: str) -> str | None:
        f = read_json(f"ai/promises/{pid}.json", default=None)
        return f.get("lastReview") if f else None

    picks: list[dict] = []
    for pid, d in assigned.items():
        if d == today_n and pid in by_id:
            picks.append({"id": pid, "reason": f"rotation day {today_n}"})
    max_age = int(cfg.get("watchlist_max_age_days", 30))
    in_slice = {p["id"] for p in picks}
    for pid in sorted(watchlist_ids(people)):
        if pid in by_id and pid not in in_slice:
            lr = last_review(pid)
            if lr is None or (day - date.fromisoformat(lr)).days > max_age:
                picks.append({"id": pid, "reason": f"watchlist, last review {lr or 'never'}"})
    # Catch-up: people whose rotation day has already come round since `start` but who still
    # have no file (skipped, e.g. the Wayback Machine was down). Lowest priority.
    elapsed = (day - date.fromisoformat(str(rot.get("start")))).days
    chosen = {p["id"] for p in picks}
    for pid, d in sorted(assigned.items(), key=lambda x: x[1]):
        if pid in by_id and pid not in chosen and d - 1 < elapsed and last_review(pid) is None and d != today_n:
            picks.append({"id": pid, "reason": f"catch-up: rotation day {d} passed, never reviewed"})
    for p in picks:
        person = by_id[p["id"]]
        lr = last_review(p["id"])
        p.update(name=person["name"], chamber=person["chamber"], state=person["state"], district=person.get("district"),
                 party=person.get("party"), lastReview=lr, firstTime=lr is None,
                 file=f"site/public/data/ai/promises/{p['id']}.json")
    # Today's rotation slice first, then overdue watchlist people, then catch-ups,
    # oldest review first, so a cap only pushes extras to a later day.
    rank = lambda r: 0 if r.startswith("rotation") else 1 if r.startswith("watchlist") else 2  # noqa: E731
    picks.sort(key=lambda p: (rank(p["reason"]), p["lastReview"] or "0000"))
    cap = int(cfg.get("max_people_per_run", 25))
    return {
        "date": day.isoformat(), "cycleDays": n, "rotationDay": today_n,
        "count": min(len(picks), cap), "deferred": [p["id"] for p in picks[cap:]],
        "unassigned": unassigned,
        "people": picks[:cap],
        "rules": {"maxQuoteWords": cfg.get("max_quote_words", 60), "maxPromises": cfg["max_promises_per_person"],
                  "maxPerCampaign": cfg["max_promises_per_campaign"]},
    }


# --------------------------------------------------------------------------- news

def news_plan(day: date) -> dict:
    cfg = ai_cfg().get("news") or {}
    rot_days = max(1, int(cfg.get("rotation_days", 7)))
    window = int(cfg.get("window_days", 14))
    cap = int(cfg.get("max_people_per_run", 90))
    all_people = (read_json("index.json") or {}).get("people", [])
    wl = watchlist_ids([p for p in all_people if p.get("chamber") != "executive"])
    slot = day.toordinal() % rot_days
    since = (day - timedelta(days=window)).isoformat()
    picks, skipped_no_new = [], 0
    for p in all_people:
        pid = p["id"]
        due = pid in wl or int(hashlib.sha1(pid.encode()).hexdigest(), 16) % rot_days == slot
        if not due:
            continue
        news = read_json(f"news/{pid}.json", default=None) or {}
        items = [i for i in news.get("items") or [] if (i.get("date") or "") >= since]
        prev = read_json(f"ai/news/{pid}.json", default=None) or {}
        newest_done = prev.get("newestStory") or ""
        new = [i for i in items if (i.get("date") or "") > newest_done]
        if not new:
            skipped_no_new += 1
            continue
        picks.append({
            "id": pid, "name": p["name"], "role": p.get("role"), "party": p.get("party"), "state": p.get("state"),
            "reason": "watchlist" if pid in wl else f"rotation slot {slot} of {rot_days}",
            "previousSynopsis": prev.get("synopsis"), "previousDate": prev.get("date"),
            "newStories": len(new),
            "stories": [{k: i.get(k) for k in ("date", "title", "outlet", "url", "video")} for i in items],
            "footage": news.get("footage"),
            "file": f"site/public/data/ai/news/{pid}.json",
        })
    picks.sort(key=lambda x: (x["reason"] != "watchlist", -x["newStories"]))
    return {"date": day.isoformat(), "windowFrom": since, "count": min(len(picks), cap),
            "deferred": [x["id"] for x in picks[cap:]], "skippedNoNewStories": skipped_no_new, "people": picks[:cap]}


# --------------------------------------------------------------------------- activity

def _rolls(chamber: str, since: str, until: str) -> list[tuple[dict, dict]]:
    """(vote file, vote) pairs from every Congress a period touches, oldest first."""
    out = []
    for c in range(congress_on(since), congress_on(until) + 1):
        f = read_json(f"votes/{chamber}-{c}.json", default=None)
        out += [(f, v) for v in (f or {}).get("votes") or []]
    return out


def activity(pid: str, since: str, until: str | None, match: str | None = None) -> dict:
    """match = comma-separated words; keeps only bills/votes/news whose text contains one (any case)."""
    until = until or today_eastern().isoformat()
    words = [w.strip().lower() for w in (match or "").split(",") if w.strip()]
    hit = lambda *texts: not words or any(w in " ".join(t or "" for t in texts).lower() for w in words)  # noqa: E731
    person = read_json(f"people/{pid}.json", default=None)
    if not person:
        raise SystemExit(f"No people/{pid}.json")
    inside = lambda d: bool(d) and since <= d[:10] <= until  # noqa: E731
    # A period can run across January 3 into a new Congress, so read every Congress it touches.
    bills = [b for c in range(congress_on(since), congress_on(until) + 1)
             for b in (read_json(f"bills/{c}.json", default=None) or {}).get("bills") or []]
    spons, cospons = [], []
    for b in bills:
        mine = b.get("sponsor") == pid
        co = pid in (b.get("cosponsors") or [])
        if not (mine or co):
            continue
        la = b.get("latestAction") or {}
        if not (inside(b.get("introduced")) or inside(la.get("date"))):
            continue
        if not hit(b.get("title"), b.get("policyArea"), la.get("text")):
            continue
        row = {"id": b["id"], "label": b["label"], "title": b.get("title"), "introduced": b.get("introduced"),
               "policyArea": b.get("policyArea"), "stage": b.get("stage"), "latestAction": la, "url": b["url"],
               "newInPeriod": inside(b.get("introduced"))}
        (spons if mine else cospons).append(row)
    votes = []
    ch = person.get("chamber")
    columns: dict[tuple, int | None] = {}
    for chamber in ("house", "senate"):  # both: some members moved from one to the other
        for vf, v in _rolls(chamber, since, until):
            key = (chamber, vf["congress"])
            if key not in columns:
                columns[key] = next((i for i, m in enumerate(vf["members"]) if m["id"] == pid), None)
            idx = columns[key]
            if idx is None or not inside(v.get("date")):
                continue
            pos = v["positions"][idx] if idx < len(v["positions"]) else "."
            if pos == "." or not hit(v.get("question"), v.get("description"), (v.get("bill") or {}).get("label")):
                continue
            votes.append({"id": v["id"], "date": v["date"], "question": v.get("question"), "description": v.get("description"),
                          "bill": (v.get("bill") or {}).get("label"), "billId": (v.get("bill") or {}).get("id"),
                          "position": pos, "positionText": (vf.get("codes") or {}).get(pos, pos), "result": v.get("result"),
                          "source": v.get("source")})
    news = [i for i in (read_json(f"news/{pid}.json", default=None) or {}).get("items") or []
            if inside(i.get("date")) and hit(i.get("title"))]
    c = person.get("contact") or {}
    return {
        "id": pid, "name": person.get("name"), "chamber": ch, "period": {"from": since, "to": until},
        "match": words or None, "term": person.get("term"),
        "officialSite": c.get("website"), "pressFeed": c.get("rss"),
        "committees": [x.get("name") for x in person.get("committees") or []],
        "sponsored": spons, "cosponsored": cospons,
        "votes": votes,
        "news": [{k: i.get(k) for k in ("date", "title", "outlet", "url", "video")} for i in news],
        "notes": ["Cosponsor dates are not stored: a cosponsored bill appears when it was introduced or had an action "
                  "in the period. Check the bill's cosponsors page on congress.gov for the exact date."],
    }


# --------------------------------------------------------------------------- wayback

def wayback(url: str, frm: str | None, to: str | None, limit: int) -> dict:
    # "site.com/*" lists the site's different pages (one row per page);
    # a plain URL lists that page's snapshots (one per day).
    params = {"url": url, "output": "json", "fl": "timestamp,original,statuscode,mimetype",
              "filter": ["statuscode:200", "mimetype:text/html"],
              "collapse": "urlkey" if url.endswith("*") else "timestamp:8"}
    if frm:
        params["from"] = frm
    if to:
        params["to"] = to
    resp = http_get("https://web.archive.org/cdx/search/cdx", params=params, min_interval=1.5, timeout=90)
    rows = resp.json() if hasattr(resp, "json") else json.loads(resp)
    rows = rows[1:] if rows else []
    if not url.endswith("*"):
        rows.sort(key=lambda r: r[0], reverse=True)
    query = "https://web.archive.org/cdx/search/cdx?" + "&".join(
        f"{k}={x}" for k, v in params.items() for x in (v if isinstance(v, list) else [v]))
    return {"query": query, "count": len(rows), "snapshots": [
        {"timestamp": r[0], "date": f"{r[0][:4]}-{r[0][4:6]}-{r[0][6:8]}", "original": r[1],
         "archived": f"https://web.archive.org/web/{r[0]}/{r[1]}"} for r in rows[:limit]]}


# --------------------------------------------------------------------------- issues (monthly)

def issues_plan(month: str) -> dict:
    first = date.fromisoformat(month + "-01")
    nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    lo, hi = first.isoformat(), (nxt - timedelta(days=1)).isoformat()
    inside = lambda d: bool(d) and lo <= d[:10] <= hi  # noqa: E731
    issues = (read_json("issues.json", default=None) or {}).get("issues") or []
    cfg = {i["id"]: i for i in load_config("issues.yaml").get("issues") or []}
    imap = read_json("ai/issue_map.json", default=None) or {}
    allvotes = {v["id"]: v for ch in ("house", "senate") for _, v in _rolls(ch, lo, hi)}
    res = []
    for i in issues:
        mapped = (imap.get("issues") or {}).get(i["id"]) or {}
        mb = {b["id"] for b in mapped.get("bills") or []}
        mv = {v["id"] for v in mapped.get("votes") or []}
        bills, votes = [], []
        for b in i.get("bills") or []:
            active = inside(b.get("introduced")) or inside((b.get("latestAction") or {}).get("date"))
            bvotes = [v for v in b.get("votes") or [] if inside(v.get("date"))]
            if active or bvotes:
                bills.append({k: b.get(k) for k in ("id", "label", "title", "popularTitle", "url", "stage", "sponsor",
                                                    "sponsorParty", "cosponsorCount", "cosponsorParties", "latestAction")}
                             | {"alreadyMapped": b["id"] in mb})
            for v in bvotes:
                full = allvotes.get(v["id"]) or {}
                votes.append({"id": v["id"], "bill": b["id"], "billLabel": b["label"], "date": v["date"],
                              "question": v.get("question"), "description": full.get("description"),
                              "result": v.get("result"), "totals": v.get("totals"), "byParty": v.get("byParty"),
                              "source": v.get("source"), "alreadyMapped": v["id"] in mv})
        res.append({"id": i["id"], "name": i["name"], "proMeans": (cfg.get(i["id"]) or {}).get("pro_means"),
                    "conMeans": (cfg.get(i["id"]) or {}).get("con_means"),
                    "candidateBills": bills, "candidateVotes": votes,
                    "mappedSoFar": {"bills": len(mb), "votes": len(mv), "caucuses": len(mapped.get("caucuses") or [])}})
    return {"month": month, "from": lo, "to": hi, "issues": res,
            "note": "Candidates come from issues.json (keyword matching, at most max_bills_listed per issue). "
                    "Also look at major_bills.json for on-topic bills the keywords missed."}


# --------------------------------------------------------------------------- today

def today_inputs() -> dict:
    t = read_json("today.json", default=None) or {}
    d = t.get("date") or today_eastern().isoformat()
    yday = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
    recent = []
    for ch in ("house", "senate"):
        for _, v in _rolls(ch, yday, d):
            if v.get("date") in (d, yday):
                recent.append({"id": v["id"], "chamber": ch, "date": v["date"], "question": v.get("question"),
                               "description": v.get("description"), "bill": v.get("bill"), "result": v.get("result"),
                               "totals": v.get("totals"), "source": v.get("source")})
    major = [b for b in (read_json("major_bills.json", default=None) or {}).get("bills") or []
             if ((b.get("latestAction") or {}).get("date") or "") >= yday][:15]
    execs = (read_json("executive/summary.json", default=None) or {}).get("people") or []
    exec_recent = [dict(x, person=p["name"]) for p in execs for x in p.get("latest") or [] if (x.get("date") or "") >= yday][:15]
    return {"date": d, "yesterday": yday, "todayFile": {"generated": t.get("generated"), "chambers": t.get("chambers")},
            "rollCalls": recent,
            "majorBillsWithNewActions": [{k: b.get(k) for k in ("id", "label", "title", "url", "stage", "latestAction")} for b in major],
            "executiveActions": [{k: x.get(k) for k in ("person", "kindText", "date", "title", "url")} for x in exec_recent]}


# --------------------------------------------------------------------------- run log

def append_log(task: str, people: list[str], problems: list[str], counts: dict, started: str | None) -> dict:
    keep = int(ai_cfg().get("runlog_keep", 400))
    log = read_json("ai/runlog.json", default=None) or {"about": "One entry per Claude scheduled-task run (newest last). "
                                                               "Written by pipeline/tools/ai_plan.py log.", "runs": []}
    entry = {"task": task, "date": today_eastern().isoformat(), "started": started or now_iso(), "finished": now_iso(),
             "people": people, "counts": counts, "problems": problems}
    log["runs"] = (log.get("runs") or []) + [entry]
    log["runs"] = log["runs"][-keep:]
    log["generated"] = now_iso()
    write_json("ai/runlog.json", log)
    return entry


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("promises"); s.add_argument("--date")
    s = sub.add_parser("news"); s.add_argument("--date")
    s = sub.add_parser("activity"); s.add_argument("id"); s.add_argument("--since", required=True); s.add_argument("--until")
    s.add_argument("--match", help="comma-separated words; keep only matching bills, votes and news")
    s = sub.add_parser("wayback"); s.add_argument("url"); s.add_argument("--from", dest="frm"); s.add_argument("--to")
    s.add_argument("--limit", type=int, default=40)
    s = sub.add_parser("issues"); s.add_argument("--month", required=True)
    sub.add_parser("today")
    s = sub.add_parser("log"); s.add_argument("--task", required=True, choices=TASKS)
    s.add_argument("--people", default=""); s.add_argument("--problem", action="append", default=[])
    s.add_argument("--count", action="append", default=[], help="key=N, repeatable"); s.add_argument("--started")
    a = ap.parse_args()
    if a.cmd == "promises":
        out(promise_plan(parse_day(a.date)))
    elif a.cmd == "news":
        out(news_plan(parse_day(a.date)))
    elif a.cmd == "activity":
        out(activity(a.id, a.since, a.until, a.match))
    elif a.cmd == "wayback":
        try:
            out(wayback(a.url, a.frm, a.to, a.limit))
        except RuntimeError as e:
            out({"error": "web.archive.org did not answer (it refuses some cloud machines and has outages). "
                          "Do not use another source for first-time promises: skip first-time people this run "
                          "and add a --problem line; they stay due and are tried again next time.",
                 "detail": str(e)[:300]})
            return 3
    elif a.cmd == "issues":
        out(issues_plan(a.month))
    elif a.cmd == "today":
        out(today_inputs())
    elif a.cmd == "log":
        counts = {}
        for c in a.count:
            k, _, v = c.partition("=")
            counts[k] = int(v) if v.lstrip("-").isdigit() else v
        out(append_log(a.task, [x for x in a.people.split(",") if x], a.problem, counts, a.started))
    return 0


if __name__ == "__main__":
    sys.exit(main())
