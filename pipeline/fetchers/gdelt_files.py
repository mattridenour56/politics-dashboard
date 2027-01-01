"""Shared helper (not a fetcher): reads GDELT's downloadable files for the `news` and `bill_news` steps.

GDELT publishes one file every 15 minutes (the Global Knowledge Graph, "GKG") listing the news pages it
read: address, headline, date, the people and other names in the text, and job titles such as "senator".
These are plain files, so there is no search limit to hit, unlike GDELT's search API, which refuses
GitHub's machines (HTTP 429).

Terms (https://www.gdeltproject.org/about.html): free for any use, with a citation and a link to GDELT.

Each file is downloaded once and boiled down to the few stories that name someone on the site or a U.S.
bill. The boiled-down copy is kept in .cache/gdelt/, so a normal night only downloads the last day. If the
cache is lost, the whole window is downloaded again (about 10 GB, a few minutes). People are matched when
a file is boiled down: someone new to the site collects stories from that night on.
"""
from __future__ import annotations

import gzip
import html
import io
import json
import re
import shutil
import time
import unicodedata
import zipfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Iterable, Iterator

import requests

from common import CACHE_DIR, USER_AGENT, read_json
from fetchers.newsutil import domain_of, title_words

# GDELT's own storage bucket. The same files as data.gdeltproject.org, whose certificate Python refuses.
BASE = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/"
HOME = "https://www.gdeltproject.org/"
VERSION = "v2"                      # change when the rules below change, so every file is read again
STEP = timedelta(minutes=15)
SETTLED = timedelta(hours=6)        # a file still missing after this long is not coming

# GKG column numbers
_DOMAIN, _URL, _THEMES, _PLACES, _PERSONS, _NAMES, _EXTRAS = 3, 4, 8, 10, 12, 23, 26

_TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.S)
_PUBLISHED = re.compile(r"<PAGE_PRECISEPUBTIMESTAMP>(\d{14})<")
_CONGRESS_ROLE = r"SENATOR|CONGRESS|REPRESENTATIVE|LAWMAKER"
_BILL_NAME = re.compile(r"\bact$")

# Words that come right before a name, as in "Sen Bernie Sanders".
_PREFIX = {
    "senate": {"sen", "sens", "senator", "senators"},
    "house": {"rep", "reps", "representative", "representatives", "congressman", "congresswoman", "delegate", "speaker"},
    "executive": {"president", "secretary", "general", "administrator", "director", "ambassador"},
}

# Everyday short forms: the roster says "Christopher Murphy", the news says "Chris Murphy".
_SHORT = {
    "abraham": ["abe"], "andrew": ["andy", "drew"], "anthony": ["tony"], "benjamin": ["ben"], "charles": ["chuck", "charlie"],
    "christopher": ["chris"], "daniel": ["dan", "danny"], "david": ["dave"], "deborah": ["debbie", "deb"],
    "donald": ["don"], "douglas": ["doug"], "edward": ["ed"], "gilbert": ["gil"], "gregory": ["greg"], "herbert": ["herb"],
    "james": ["jim", "jimmy"], "jefferson": ["jeff"], "jeffrey": ["jeff"], "jennifer": ["jen"], "jerrold": ["jerry"],
    "jonathan": ["jon"], "joseph": ["joe"], "joshua": ["josh"], "katherine": ["kathy", "katie"],
    "kenneth": ["ken"], "lawrence": ["larry"], "matthew": ["matt"], "michael": ["mike"], "nicholas": ["nick"],
    "patrick": ["pat"], "peter": ["pete"], "philip": ["phil"], "randall": ["randy"], "raymond": ["ray"],
    "richard": ["rick", "rich", "dick"], "robert": ["rob", "bob", "bobby"], "ronald": ["ron"], "samuel": ["sam"],
    "stephen": ["steve"], "steven": ["steve"], "susan": ["sue"], "theodore": ["ted"], "thomas": ["tom"],
    "timothy": ["tim"], "victoria": ["vicky"], "william": ["bill", "will"], "zachary": ["zach", "zack"],
}


def roster() -> list[dict]:
    """Everyone in index.json, with the details (first name, nickname, last name) from their own file."""
    people = (read_json("index.json", default=None) or {}).get("people") or []
    return [{**(read_json(f"people/{p['id']}.json", default=None) or {}), **p} for p in people]


def plain(name: str) -> str:
    """Lowercase, no accents or punctuation: "Chip Security Act" -> "chip security act"."""
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", re.sub(r"['.]", "", s)))


def norm(name: str) -> str:
    """A person's name for matching. Like plain(), without Jr. or III: "Ben Ray Luján" -> "ben ray lujan"."""
    words = plain(name).split()
    while len(words) > 2 and words[-1] in ("jr", "sr", "ii", "iii", "iv"):
        words.pop()
    return " ".join(words)


def first_names(person: dict) -> list[str]:
    """The roster's first name; "Zachary (Zach)" gives both."""
    return [f.strip() for f in re.split(r"[()]", person.get("first") or "") if f.strip()]


def cut_names(name: str) -> set[str]:
    """How GDELT records a name when it stops at an accented letter: "Nanette Barrag\u00e1n" -> "Nanette Barrag"
    (or "Nanette Barraga"). Nothing when too little is left to tell people apart ("Linda S")."""
    at = next((i for i, c in enumerate(name) if ord(c) > 127), None)
    if at is None or len(name[:at].split()) < 2 or len(name[:at].split()[-1]) < 3 or name[at - 1] == " ":
        return set()
    return {name[:at], name[:at] + plain(name[at])}


def role_pattern(person: dict) -> str:
    """Which GDELT job-title tags (TAX_FNCACT_...) must appear in a story about this person."""
    ch, role = person.get("chamber"), (person.get("role") or "").lower()
    if ch == "senate":
        return "SENATOR"
    if ch == "house":
        return "CONGRESS|REPRESENTATIVE|LAWMAKER|DELEGATE|SPEAKER"
    for word, tag in (("vice president", "VICE_PRESIDENT"), ("president", "PRESIDENT"), ("secretary", "SECRETARY"),
                      ("attorney general", "ATTORNEY"), ("administrator", "ADMINISTRATOR"),
                      ("director", "DIRECTOR"), ("ambassador|representative", "AMBASSADOR|REPRESENTATIVE")):
        if re.search(word, role):
            return tag
    return "PRESIDENT|SECRETARY|DIRECTOR|ADMINISTRATOR"


def name_table(people: Iterable[dict], overrides: dict, strict: Iterable[str] = (),
               headline: dict | None = None) -> tuple[dict, list[str]]:
    """{normalized name: rule} for matching, and warnings about names two people share.

    A one-word key comes from `headline` ({id: word}) and is looked for in headlines only.
    """
    strict, headline = set(strict or ()), headline or {}
    table: dict[str, dict] = {}
    shared: set[str] = set()
    for p in people:
        full = re.sub(r",.*$", "", p.get("name") or "")
        names = {full, " ".join(w for w in full.split() if not re.fullmatch(r"[A-Z]\.", w)), overrides.get(p["id"]) or ""}
        if p.get("last"):
            firsts = first_names(p)
            firsts += [s for f in firsts for s in _SHORT.get(plain(f), [])] + [p.get("nickname")]
            names |= {f"{f} {p['last']}" for f in firsts if f}
        names |= {c for n in names for c in cut_names(n)}
        rule = {"id": p["id"], "roles": role_pattern(p), "chamber": p.get("chamber"),
                "state": p.get("state") if p["id"] in strict else None}
        for n in {norm(x) for x in names}:
            if len(n.split()) < 2:
                continue
            if n in table and table[n]["id"] != p["id"]:
                shared.add(n)
            table[n] = rule
        if headline.get(p["id"]):
            table[plain(headline[p["id"]])] = rule
    for n in shared:
        del table[n]
    return table, [f'"{n}" is the name of more than one person here, so it is not searched.' for n in sorted(shared)]


def _entries(cell: str) -> Iterator[str]:
    """"Bernie Sanders,120;Jane Doe,300" -> names."""
    for part in cell.split(";"):
        name = part.rsplit(",", 1)[0]
        if name:
            yield name


def clean_title(raw: str, domain: str) -> tuple[str | None, str | None]:
    """(headline, outlet name). Cuts " - The Paper" when it matches the site's address; None for non-headlines."""
    t = re.sub(r"\s+", " ", html.unescape(html.unescape(raw or ""))).strip()
    site = re.sub(r"[^a-z0-9]", "", domain.lower())
    outlet = None
    m = re.match(r"(.+)\s[-|\u2013\u2014]\s([^|]+)$", t)
    if m:
        tail = re.sub(r"[^a-z0-9]", "", m.group(2).lower())
        if len(tail) >= 3 and (tail in site or re.sub(r"^the", "", tail) in site):
            t, outlet = m.group(1).strip(" |-"), m.group(2).strip()
    head = t.split(" | ")[0]
    if len(title_words(head)) >= 5:    # "Senate passes bill to avert shutdown | National News | News"
        t = head
    letters = [c for c in t if c.isalpha()]
    if len(title_words(t)) < 3 or sum(c.isascii() for c in letters) < 0.8 * len(letters):
        return None, outlet            # "Home", a site name, or not in English
    return t, outlet


def people_in(row: list[str], table: dict, title: str) -> list[str]:
    """Ids of the people a story names, when it also uses their kind of job title."""
    ids = set()
    tags = None
    found: dict[str, dict] = {}
    titled = set()
    for name in _entries(row[_PERSONS]):
        rule = table.get(norm(name))
        if rule:
            found[rule["id"]] = rule
    for name in _entries(row[_NAMES]):
        words = norm(name).split()
        for k in (2, 3, 4):
            rule = table.get(" ".join(words[-k:])) if len(words) >= k else None
            if rule and len(words) == k:
                found[rule["id"]] = rule
            elif rule and words[-k - 1] in _PREFIX.get(rule["chamber"], ()):
                found[rule["id"]] = rule
                titled.add(rule["id"])
    for word in title_words(title):
        if word in table:
            found[table[word]["id"]] = table[word]
    for pid, rule in found.items():
        if tags is None:
            tags = " ".join(t for t in _entries(row[_THEMES]) if t.startswith("TAX_FNCACT_"))
        if pid not in titled and not re.search(rf"TAX_FNCACT_(?:{rule['roles']})", tags):
            continue
        # GDELT files Puerto Rico as a country of its own, RQ.
        if rule["state"] and ("#RQ#" if rule["state"] == "PR" else f"#US{rule['state']}#") not in row[_PLACES]:
            continue
        ids.add(pid)
    return sorted(ids)


def bills_in(row: list[str]) -> list[str]:
    """Names ending in "Act" in a story that also mentions members of Congress or a U.S. place."""
    if "#US#" not in row[_PLACES] and not re.search(rf"TAX_FNCACT_(?:{_CONGRESS_ROLE})", row[_THEMES]):
        return []
    return sorted({n for n in map(plain, _entries(row[_NAMES])) if _BILL_NAME.search(n)})


def _iso(stamp: str) -> str:
    return datetime.strptime(stamp, "%Y%m%d%H%M%S").strftime("%Y-%m-%dT%H:%M:%SZ")


def boil_down(text: str, stamp: str, table: dict) -> list[dict]:
    """The stories in one GKG file that name someone on the site or a bill."""
    out = []
    for line in text.split("\n"):
        row = line.split("\t")
        if len(row) <= _EXTRAS or not row[_URL].startswith("http"):
            continue
        m = _TITLE.search(row[_EXTRAS])
        title, outlet = clean_title(m.group(1) if m else "", row[_DOMAIN])
        if not title:
            continue
        ids, bills = people_in(row, table, title), bills_in(row)
        if not ids and not bills:
            continue
        date = stamp
        m = _PUBLISHED.search(row[_EXTRAS])
        if m and m.group(1) < stamp:
            date = m.group(1)
        try:
            date = _iso(date)
        except ValueError:             # an impossible date on the page
            date = _iso(stamp)
        out.append({"url": row[_URL], "title": title, "outlet": outlet, "domain": domain_of(row[_URL]) or row[_DOMAIN],
                    "date": date, "people": ids, "bills": bills})
    return out


# ---------------------------------------------------------------- downloading

_table: dict = {}


def _set_table(table: dict) -> None:
    _table.clear()
    _table.update(table)


def _path(stamp: str):
    return CACHE_DIR / "gdelt" / VERSION / f"{stamp}.json.gz"


def _fetch(stamp: str) -> str:
    """Download and boil down one file. "ok", "missing" (GDELT has no such file) or an error message."""
    err = ""
    for attempt in range(3):
        try:
            r = requests.get(f"{BASE}{stamp}.gkg.csv.zip", timeout=60, headers={"User-Agent": USER_AGENT})
            if r.status_code == 404:
                return "missing"
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                text = z.read(z.namelist()[0]).decode("utf-8", "replace")
            path = _path(stamp)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(json.dumps(boil_down(text, stamp, _table), ensure_ascii=False).encode()))
            tmp.replace(path)
            return "ok"
        except (requests.RequestException, zipfile.BadZipFile, OSError) as e:
            err = f"{type(e).__name__}: {e}"[:200]
            time.sleep(2 * (attempt + 1))
    return err


def stamps(now: datetime, days: int) -> list[str]:
    """Names of the 15-minute files of the last `days` days, newest first. The newest is 30+ minutes old."""
    t = now.astimezone(timezone.utc) - timedelta(minutes=30)
    t = t.replace(minute=t.minute - t.minute % 15, second=0, microsecond=0)
    return [(t - STEP * i).strftime("%Y%m%d%H%M%S") for i in range(int(days * 96))]


def load(people: list[dict], cfg: dict, days: int, now: datetime | None = None) -> dict:
    """Stories of the last `days` days: {"stories": [...], "files": read, "expected": n, "warnings": [...]}.

    Raises RuntimeError when no recent file could be read, so callers keep their previous data.
    """
    now = now or datetime.now(timezone.utc)
    table, warnings = name_table(people, cfg.get("name_overrides") or {}, cfg.get("strict_state_match"),
                                 cfg.get("headline_words"))
    wanted = stamps(now, days)
    todo = [s for s in wanted if not _path(s).exists()]
    deadline = time.time() + 60 * float(cfg.get("max_minutes_per_run", 40))
    results: dict[str, str] = {}
    workers = max(1, int(cfg.get("parallel_downloads", 4)))
    if todo:
        with ProcessPoolExecutor(workers, initializer=_set_table, initargs=(table,)) as pool:
            i, size = 0, 2 * workers                       # a small first batch: if it all fails, GDELT is down
            while i < len(todo):                           # newest first, so running out of time loses the oldest
                if time.time() > deadline:
                    warnings.append(f"Ran out of time: {len(todo) - i} older GDELT files wait for the next run.")
                    break
                batch = todo[i:i + size]
                results.update(zip(batch, pool.map(_fetch, batch)))
                if not any(v == "ok" for v in results.values()):
                    break
                i, size = i + size, 48
    settled = (now - SETTLED).strftime("%Y%m%d%H%M%S")
    missing = [s for s, v in results.items() if v == "missing" and s < settled]
    failed = {s: v for s, v in results.items() if v not in ("ok", "missing")}
    if missing:
        warnings.append(f"{len(missing)} of {len(wanted)} GDELT files do not exist (a gap at GDELT).")
    if failed:
        warnings.append(f"{len(failed)} GDELT files could not be read; first error: {next(iter(failed.values()))}")

    stories, read = [], 0
    for s in wanted:
        try:
            stories.extend(json.loads(gzip.decompress(_path(s).read_bytes())))
            read += 1
        except FileNotFoundError:
            continue
        except (OSError, EOFError, ValueError):            # a damaged copy: read it again next time
            _path(s).unlink(missing_ok=True)
    if not any(_path(s).exists() for s in wanted[:192]):
        raise RuntimeError("No GDELT file from the last 2 days could be read"
                           + (f": {next(iter(failed.values()))}" if failed else "."))
    if _path(wanted[0]).parent.exists():
        for f in _path(wanted[0]).parent.glob("*.json.gz"):
            if f.name[:14] < wanted[-1]:
                f.unlink()
        for d in (CACHE_DIR / "gdelt").iterdir():          # copies made with older matching rules
            if d.is_dir() and d.name != VERSION:
                shutil.rmtree(d, ignore_errors=True)
    print(f"    GDELT files: {read} of {len(wanted)} ({sum(v == 'ok' for v in results.values())} downloaded now), "
          f"{len(stories)} stories", flush=True)
    return {"stories": stories, "files": read, "expected": len(wanted), "warnings": warnings}
