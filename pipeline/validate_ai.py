"""Check every file under site/public/data/ai/ before it is committed.

Usage (from the repo root):
    python pipeline/validate_ai.py                 # check everything; compare history with HEAD
    python pipeline/validate_ai.py --base origin/main
    python pipeline/validate_ai.py --no-history    # skip the append-only check
    python pipeline/validate_ai.py --hold-back site/dist/data
        # publishing only: remove every file with an ERROR from the BUILT site (never from the
        # repo), list them in held.json there for the Status page, and exit 0

Checks:
  1. Shape: each file against its JSON Schema in schemas/ (required fields, URL and date
     formats, allowed status values).
  2. References: person ids exist in index.json; issue ids in config/issues.yaml; bill and
     roll-call ids in bills/*.json and votes/*.json; caucus ids in config/caucuses.yaml.
  3. Sense: no date in the future; no API key in any text; a promise's status equals its
     latest progress entry; progress entries in date order; quotes no longer than
     ai.promises.max_quote_words (config/pipeline.yaml); no more active promises than
     ai.promises.max_promises_per_person (and a WARNING above max_promises_per_campaign from
     one campaign); promise status values exist in config/scoring.yaml.
  4. History (append-only): compared with the same file at --base (default HEAD), no promise
     disappears, a promise's text/quote/source never changes, and earlier progress entries
     are kept exactly as they were.
  5. News summaries are backed by articles that were read (config/guards.yaml -> news): at least
     `min_articles_read` different article pages in `sources`, none of them a Google News link,
     and a `storiesRead` that is not lower than the number of sources. The honest fix for a
     summary that fails is to remove it, never to raise the number.

People who have left Congress (or the cabinet) keep their files as history; that is a WARNING.

Prints ERROR and WARNING lines; exits 1 if there is any ERROR. Never prints secrets.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import DATA_DIR, ROOT, eastern_now, load_config, load_pipeline_config, now_iso  # noqa: E402

SCHEMA_DIR = ROOT / "schemas"
AI = DATA_DIR / "ai"
SECRET = re.compile(r"(api_key|apikey)=(?!REDACTED)", re.I)
DATE_KEYS = {"date", "added", "lastReview", "snapshotDate", "published", "updated", "to", "end", "from", "start"}


class Report:
    def __init__(self, base: str = "HEAD") -> None:
        self.base = base
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.by_file: dict[str, list[str]] = {}

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")
        self.by_file.setdefault(where, []).append(msg)

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"{where}: {msg}")


# --------------------------------------------------------------------------- schema

def validators() -> dict:
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource

    schemas = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in SCHEMA_DIR.glob("*.schema.json")}
    registry = Registry().with_resources([(name, Resource.from_contents(s)) for name, s in schemas.items()])
    return {name.removesuffix(".schema.json"): Draft202012Validator(s, registry=registry)
            for name, s in schemas.items() if name != "defs.schema.json"}


def schema_for(rel: str) -> str | None:
    if rel.startswith("promises/"):
        return "promises"
    if rel.startswith("news/"):
        return "news"
    return {"today.json": "today", "issue_map.json": "issue_map", "polls.json": "polls", "runlog.json": "runlog"}.get(rel)


# --------------------------------------------------------------------------- reference data

class Refs:
    def __init__(self) -> None:
        idx = json.loads((DATA_DIR / "index.json").read_text(encoding="utf-8"))
        self.people = {p["id"]: p for p in idx["people"]}
        former = DATA_DIR / "former.json"
        self.former = ({p["id"] for p in json.loads(former.read_text(encoding="utf-8")).get("people") or []}
                       if former.exists() else set())
        self.issues = {i["id"] for i in load_config("issues.yaml").get("issues") or []}
        self.caucuses = {c["id"] for c in load_config("caucuses.yaml").get("caucuses") or []}
        sc = load_config("scoring.yaml").get("promise_adherence") or {}
        self.statuses = set(sc.get("status_points") or {})
        pc = (load_pipeline_config().get("ai") or {}).get("promises") or {}
        self.max_quote = int(pc.get("max_quote_words", 60))
        self.max_promises = int(pc["max_promises_per_person"])
        self.max_per_campaign = int(pc["max_promises_per_campaign"])
        ng = load_config("guards.yaml").get("news") or {}
        self.min_articles = int(ng.get("min_articles_read", 2))
        self.not_articles = tuple(ng.get("not_articles") or [])
        self._bills: dict[str, set | None] = {}
        self.votes: set[str] = set()
        for f in DATA_DIR.glob("votes/*-*.json"):
            try:
                self.votes |= {v["id"] for v in json.loads(f.read_text(encoding="utf-8")).get("votes") or []}
            except (json.JSONDecodeError, OSError):
                pass

    def bill_known(self, bid: str) -> bool | None:
        congress = bid.rsplit("-", 1)[-1]
        if congress not in self._bills:
            f = DATA_DIR / "bills" / f"{congress}.json"
            self._bills[congress] = ({b["id"] for b in json.loads(f.read_text(encoding="utf-8")).get("bills") or []}
                                     if f.exists() else None)
        known = self._bills[congress]
        return None if known is None else bid in known


def walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, obj


def generic_checks(rel: str, data, rep: Report, latest: str) -> None:
    for path, v in walk(data):
        if isinstance(v, str):
            if SECRET.search(v):
                rep.err(rel, f"{path} contains an API key parameter; strip it")
            key = path.rsplit(".", 1)[-1].split("[")[0]
            if key in DATE_KEYS and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) and v > latest:
                rep.err(rel, f"{path} = {v} is in the future")


def check_bill(rel: str, where: str, bid: str, refs: Refs, rep: Report) -> None:
    k = refs.bill_known(bid)
    if k is False:
        rep.err(rel, f"{where}: bill {bid} is not in bills/{bid.rsplit('-', 1)[-1]}.json")
    elif k is None:
        rep.warn(rel, f"{where}: no bills file to check {bid} against")


def check_vote(rel: str, where: str, vid: str, refs: Refs, rep: Report) -> None:
    if vid not in refs.votes:
        rep.err(rel, f"{where}: roll call {vid} is not in votes/*.json")


# --------------------------------------------------------------------------- per file

def check_person(rel: str, pid: str, known: bool, where: str, rep: Report) -> None:
    """Someone who left office keeps the file they already had; a new file for an unknown id is a mistake."""
    if known:
        return
    if at_base(rep.base, AI / rel) is not None:
        rep.warn(rel, f"{pid} is no longer {where}; the file is kept as history")
    else:
        rep.err(rel, f"{pid} is not {where}")


def article_key(url: str, not_articles: tuple[str, ...]) -> str | None:
    """A web page's address without the parts that don't change the page; None if it isn't an article page."""
    u = urlparse(url)
    host = (u.hostname or "").removeprefix("www.").removeprefix("m.")
    path = u.path.rstrip("/")
    if not host or not path or any(host == x or host.endswith("." + x) for x in not_articles):
        return None
    return f"{host}{path}?{u.query}" if "id=" in u.query else host + path


def check_promises(rel: str, d: dict, refs: Refs, rep: Report) -> None:
    pid = Path(rel).stem
    if d.get("id") != pid:
        rep.err(rel, f"id {d.get('id')} does not match the file name")
    p = refs.people.get(pid) or {}
    check_person(rel, pid, p.get("chamber") in ("house", "senate"), "a current member of Congress in index.json", rep)
    promises = d.get("promises") or []
    live = [x for x in promises if not x.get("retired")]
    if d.get("status") == "ok" and not live:
        rep.err(rel, "status is ok but no promises are listed")
    if d.get("status") != "ok" and live:
        rep.err(rel, f"status is {d.get('status')} but promises are listed")
    if len(live) > refs.max_promises:
        rep.err(rel, f"{len(live)} active promises; the limit is {refs.max_promises}")
    # Which campaign a promise is from is judged by its archived page's date (two-year election
    # cycles). A special election can put two campaigns in one cycle, so this is only a warning.
    cycles: dict[int, int] = {}
    for x in live:
        year = str(x.get("snapshotDate", ""))[:4]
        if year.isdigit():
            cycle = int(year) + int(year) % 2
            cycles[cycle] = cycles.get(cycle, 0) + 1
    for cycle, n in sorted(cycles.items()):
        if n > refs.max_per_campaign:
            rep.warn(rel, f"{n} active promises from the {cycle} campaign; take at most {refs.max_per_campaign} from one campaign")
    seen = set()
    for i, pr in enumerate(promises):
        w = f"promises[{i}] ({pr.get('id')})"
        if pr.get("id") in seen:
            rep.err(rel, f"{w}: duplicate promise id")
        seen.add(pr.get("id"))
        if not str(pr.get("id", "")).startswith(pid + "-p"):
            rep.err(rel, f"{w}: promise id must start with {pid}-p")
        if pr.get("issue") is not None and pr["issue"] not in refs.issues:
            rep.err(rel, f"{w}: issue '{pr['issue']}' is not in config/issues.yaml (use null and a topic)")
        words = len(str(pr.get("quote", "")).split())
        if words > refs.max_quote:
            rep.err(rel, f"{w}: quote is {words} words; the limit is {refs.max_quote}")
        prog = pr.get("progress") or []
        if prog and pr.get("status") != prog[-1].get("status"):
            rep.err(rel, f"{w}: status '{pr.get('status')}' must equal the latest progress entry's '{prog[-1].get('status')}'")
        if pr.get("status") not in refs.statuses:
            rep.err(rel, f"{w}: status '{pr.get('status')}' is not in config/scoring.yaml status_points")
        last = ""
        for j, e in enumerate(prog):
            ew = f"{w}.progress[{j}]"
            if e.get("date", "") < last:
                rep.err(rel, f"{ew}: entries must be in date order (append new ones at the end)")
            last = e.get("date", "")
            per = e.get("period") or {}
            if per.get("from", "") > per.get("to", ""):
                rep.err(rel, f"{ew}: period.from is after period.to")
            for k, ev in enumerate(e.get("evidence") or []):
                if ev.get("billId"):
                    check_bill(rel, f"{ew}.evidence[{k}]", ev["billId"], refs, rep)
                if ev.get("voteId"):
                    check_vote(rel, f"{ew}.evidence[{k}]", ev["voteId"], refs, rep)
            if e.get("status") != "no_visible_action" and not e.get("evidence"):
                rep.err(rel, f"{ew}: status '{e.get('status')}' needs at least one evidence link")
        if prog and d.get("lastReview", "") < prog[-1].get("date", ""):
            rep.err(rel, f"{w}: lastReview is older than the latest progress entry")


def check_news(rel: str, d: dict, refs: Refs, rep: Report) -> None:
    pid = Path(rel).stem
    if d.get("id") != pid:
        rep.err(rel, f"id {d.get('id')} does not match the file name")
    check_person(rel, pid, pid in refs.people, "in index.json", rep)
    sources = d.get("sources") or []
    pages = {k for k in (article_key(s.get("url", ""), refs.not_articles) for s in sources) if k}
    read = d.get("storiesRead")
    remove = ("Remove this file (or restore the previous one) and add a --problem line; "
              "do not change storiesRead to anything but the true number.")
    if len(pages) < refs.min_articles:
        rep.err(rel, f"only {len(pages)} different article page(s) in sources; a summary needs at least "
                     f"{refs.min_articles} that were opened and read (Google News links do not count). {remove}")
    if isinstance(read, int) and read < refs.min_articles:
        rep.err(rel, f"storiesRead is {read}; a summary needs at least {refs.min_articles} articles read. {remove}")
    elif isinstance(read, int) and read < len(sources):
        rep.err(rel, f"storiesRead is {read} but {len(sources)} sources are listed; list only pages that were read.")
    news_file = DATA_DIR / "news" / f"{pid}.json"
    if news_file.exists():
        items = json.loads(news_file.read_text(encoding="utf-8")).get("items") or []
        urls = {i.get("url") for i in items}
        domains = {i.get("domain", "").removeprefix("www.") for i in items}
        for s in d.get("sources") or []:
            host = (urlparse(s.get("url", "")).hostname or "").removeprefix("www.")
            if s.get("url") not in urls and host not in domains and not any(host.endswith("." + x) for x in domains if x):
                rep.warn(rel, f"source {s.get('url')} is not one of the stories in news/{pid}.json; make sure it is real")
    sentences = len(re.findall(r"[.!?](\s|$)", d.get("synopsis", "")))
    if sentences > 5:
        rep.warn(rel, f"synopsis has about {sentences} sentences; aim for 2-4")


def check_today(rel: str, d: dict, refs: Refs, rep: Report) -> None:
    for i, it in enumerate(d.get("items") or []):
        for b in it.get("bills") or []:
            check_bill(rel, f"items[{i}]", b, refs, rep)
        for v in it.get("votes") or []:
            check_vote(rel, f"items[{i}]", v, refs, rep)
        for p in it.get("people") or []:
            if p in refs.former:
                rep.warn(rel, f"items[{i}]: person {p} has left Congress since this was written")
            elif p not in refs.people:
                rep.err(rel, f"items[{i}]: person {p} is not in index.json")


def check_issue_map(rel: str, d: dict, refs: Refs, rep: Report) -> None:
    for iid, m in (d.get("issues") or {}).items():
        if iid not in refs.issues:
            rep.err(rel, f"issue '{iid}' is not in config/issues.yaml")
        for kind in ("bills", "votes", "caucuses"):
            ids = [x.get("id") for x in m.get(kind) or []]
            dup = {x for x in ids if ids.count(x) > 1}
            if dup:
                rep.err(rel, f"{iid}.{kind}: listed twice: {', '.join(sorted(dup))}")
        for i, b in enumerate(m.get("bills") or []):
            check_bill(rel, f"{iid}.bills[{i}]", b["id"], refs, rep)
        for i, v in enumerate(m.get("votes") or []):
            check_vote(rel, f"{iid}.votes[{i}]", v["id"], refs, rep)
        for i, c in enumerate(m.get("caucuses") or []):
            if c.get("id") not in refs.caucuses:
                rep.err(rel, f"{iid}.caucuses[{i}]: caucus '{c.get('id')}' is not in config/caucuses.yaml")


def check_polls(rel: str, d: dict, refs: Refs, rep: Report) -> None:
    for iid in d.get("issues") or {}:
        if iid not in refs.issues:
            rep.err(rel, f"issues: '{iid}' is not in config/issues.yaml")
    ids = [p.get("id") for p in d.get("polls") or []]
    for x in {x for x in ids if ids.count(x) > 1}:
        rep.err(rel, f"poll id {x} is used twice")
    for i, p in enumerate(d.get("polls") or []):
        w = f"polls[{i}] ({p.get('id')})"
        if p.get("issue") not in refs.issues:
            rep.err(rel, f"{w}: issue '{p.get('issue')}' is not in config/issues.yaml")
        fd = p.get("fieldDates") or {}
        if fd.get("start", "") > fd.get("end", ""):
            rep.err(rel, f"{w}: fieldDates.start is after end")
        total = sum(r.get("pct", 0) for r in p.get("results") or [])
        if total > 102:
            rep.warn(rel, f"{w}: answers add up to {total}%; fine only if more than one answer was allowed")
        for b in (p.get("related") or {}).get("bills") or []:
            check_bill(rel, w, b, refs, rep)
        for v in (p.get("related") or {}).get("votes") or []:
            check_vote(rel, w, v, refs, rep)


CHECKS = {"promises": check_promises, "news": check_news, "today": check_today,
          "issue_map": check_issue_map, "polls": check_polls}


# --------------------------------------------------------------------------- history

def at_base(base: str, path: Path) -> dict | None:
    rel = path.relative_to(ROOT).as_posix()
    try:
        out = subprocess.run(["git", "show", f"{base}:{rel}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def hold_back(built: Path, rep: Report) -> None:
    """Take files with errors out of the built site and say so in held.json (shown on the Status page)."""
    if not (built / "ai").is_dir():
        raise SystemExit(f"{built}/ai not found: build the site first and pass its data folder.")
    if built.resolve() == DATA_DIR.resolve():
        raise SystemExit("--hold-back is for the built site (site/dist/data), not for the repo's own data.")
    held = []
    for rel, msgs in sorted(rep.by_file.items()):
        (built / "ai" / rel).unlink(missing_ok=True)
        held.append({"file": f"ai/{rel}", "reasons": [m[:300] for m in msgs[:5]]})
        print(f"HELD BACK ai/{rel}")
    (built / "held.json").write_text(json.dumps({"generated": now_iso(), "held": held}, ensure_ascii=False, indent=1) + "\n",
                                     encoding="utf-8")


def check_history(rel: str, new: dict, old: dict, rep: Report) -> None:
    now = {p.get("id"): p for p in new.get("promises") or []}
    for p in old.get("promises") or []:
        q = now.get(p.get("id"))
        if q is None:
            rep.err(rel, f"promise {p.get('id')} was deleted; never delete a promise (set 'retired' instead)")
            continue
        for k in ("text", "quote", "source", "snapshotDate", "added"):
            if p.get(k) != q.get(k):
                rep.err(rel, f"promise {p.get('id')}: '{k}' changed; recorded promises are never edited")
        old_prog, new_prog = p.get("progress") or [], q.get("progress") or []
        if new_prog[:len(old_prog)] != old_prog:
            rep.err(rel, f"promise {p.get('id')}: earlier progress entries were changed or removed; only append new ones")


# --------------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="HEAD", help="git ref to compare history with (default HEAD)")
    ap.add_argument("--no-history", action="store_true", help="skip the append-only check")
    ap.add_argument("--hold-back", metavar="BUILT_DATA_DIR", type=Path,
                    help="remove files with errors from the built site instead of failing")
    args = ap.parse_args()
    rep = Report(args.base)
    if not AI.exists():
        print("No site/public/data/ai/ folder yet; nothing to check.")
        return 0
    vals = validators()
    refs = Refs()
    latest = (eastern_now().date() + timedelta(days=1)).isoformat()
    n = 0
    for path in sorted(AI.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(AI).as_posix()
        kind = schema_for(rel)
        if kind is None or path.suffix != ".json":
            rep.err(rel, "unexpected file under ai/ (allowed: promises/*.json, news/*.json, today.json, "
                         "issue_map.json, polls.json, runlog.json)")
            continue
        n += 1
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            rep.err(rel, f"not valid JSON: {e}")
            continue
        for e in sorted(vals[kind].iter_errors(data), key=lambda e: list(e.absolute_path)):
            loc = "/".join(str(x) for x in e.absolute_path) or "(top)"
            rep.err(rel, f"schema: at {loc}: {e.message[:300]}")
        generic_checks(rel, data, rep, latest)
        if kind in CHECKS and isinstance(data, dict):
            CHECKS[kind](rel, data, refs, rep)
        if kind == "promises" and not args.no_history:
            old = at_base(args.base, path)
            if old:
                check_history(rel, data, old, rep)
    for w in rep.warnings:
        print(f"WARNING {w}")
    for e in rep.errors:
        print(f"ERROR {e}")
    print(f"Checked {n} files under site/public/data/ai/: {len(rep.errors)} errors, {len(rep.warnings)} warnings.")
    if args.hold_back:
        hold_back(args.hold_back, rep)
        return 0
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
