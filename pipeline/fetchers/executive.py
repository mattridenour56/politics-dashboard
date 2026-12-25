"""Executive-branch actions from the Federal Register (free API, no key).

For the last `executive.days` days (config/pipeline.yaml):
  - President: presidential documents signed by the President (executive orders,
    memoranda, proclamations; kinds in `presidential_types`).
  - Each cabinet member with a `federal_register_agency` slug in config/executive.yaml:
    that agency's final rules and proposed rules, plus notices that are flagged
    significant or whose title/action matches `notice_keywords`.
  - Each department's press-release RSS feed, when `press_rss` is set in
    config/executive.yaml.

Writes: executive/{id}.json per executive person, and executive/summary.json
(latest few per person, for the Executive page). Shapes in docs/DATA.md.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import date, timedelta, timezone
from email.utils import parsedate_to_datetime

from common import DATA_DIR, http_get, load_config, load_pipeline_config, now_iso, write_json

NAME = "executive"
API = "https://www.federalregister.gov/api/v1/documents.json"
FIELDS = ["title", "type", "subtype", "abstract", "action", "document_number", "html_url", "pdf_url",
          "publication_date", "signing_date", "executive_order_number", "significant", "agencies",
          "effective_on", "comments_close_on"]
KIND = {"Rule": "final_rule", "Proposed Rule": "proposed_rule", "Notice": "notice"}
KIND_TEXT = {"executive_order": "Executive order", "memorandum": "Memorandum", "proclamation": "Proclamation",
             "determination": "Determination", "presidential_notice": "Presidential notice",
             "final_rule": "Final rule", "proposed_rule": "Proposed rule", "notice": "Notice",
             "press_release": "Press release"}


def fr_search(conditions: dict, gap: float) -> tuple[list[dict], str]:
    """All pages of a Federal Register search. Returns (results, human search URL)."""
    params: list[tuple[str, str]] = [("per_page", "1000"), ("order", "newest")]
    for k, v in conditions.items():
        for x in (v if isinstance(v, list) else [v]):
            params.append((f"conditions[{k}]" + ("[]" if isinstance(v, list) else ""), str(x)))
    params += [("fields[]", f) for f in FIELDS]
    results: list[dict] = []
    url: str | None = API
    p: list[tuple[str, str]] | None = params
    for _ in range(20):
        resp = http_get(url, params=p, min_interval=gap, timeout=90, cache_hours=6)  # type: ignore[arg-type]
        data = json.loads(resp if isinstance(resp, bytes) else resp.content)
        results += data.get("results") or []
        url, p = data.get("next_page_url"), None
        if not url:
            break
    human = "https://www.federalregister.gov/documents/search?" + "&".join(
        f"{k}={v}" for k, v in params if k.startswith("conditions"))
    return results, human


def to_item(d: dict, routine_prefixes: tuple[str, ...] = ()) -> dict:
    t = d.get("type")
    if t == "Presidential Document":
        sub = (d.get("subtype") or "").lower().replace(" ", "_")
        kind = "presidential_notice" if sub == "notice" else sub or "presidential_document"
    else:
        kind = KIND.get(t, (t or "document").lower().replace(" ", "_"))
    abstract = (d.get("abstract") or "").strip() or None
    if abstract and len(abstract) > 400:
        abstract = abstract[:397].rsplit(" ", 1)[0] + "…"
    return {
        "id": d.get("document_number"),
        "kind": kind,
        "kindText": KIND_TEXT.get(kind, kind.replace("_", " ").capitalize()),
        "date": d.get("publication_date"),
        "signed": d.get("signing_date"),
        "number": d.get("executive_order_number"),
        "title": d.get("title"),
        "action": d.get("action"),
        "abstract": abstract,
        "significant": d.get("significant"),
        "agencies": [a.get("name") for a in d.get("agencies") or [] if a.get("name")],
        "effective": d.get("effective_on"),
        "commentsClose": d.get("comments_close_on"),
        "url": d.get("html_url"),
        "pdf": d.get("pdf_url"),
        "routine": bool(routine_prefixes) and (d.get("title") or "").lower().startswith(routine_prefixes),
        "source": "federal_register",
    }


def keep_notice(d: dict, words: list[str]) -> bool:
    if d.get("significant"):
        return True
    text = f"{d.get('title') or ''} {d.get('action') or ''}".lower()
    return any(w.lower() in text for w in words)


def press_items(url: str, limit: int, since: str) -> list[dict]:
    resp = http_get(url, min_interval=2.0, timeout=60, retries=3)
    root = ET.fromstring(resp if isinstance(resp, bytes) else resp.content)
    out = []
    for it in root.iter("item"):
        d = None
        if it.findtext("pubDate"):
            try:
                d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc).date().isoformat()
            except (TypeError, ValueError):
                d = None
        if d and d < since:
            continue
        link = (it.findtext("link") or "").strip()
        if not link:
            continue
        out.append({"id": link, "kind": "press_release", "kindText": "Press release", "date": d, "signed": None,
                    "number": None, "title": (it.findtext("title") or "").strip(), "action": None, "abstract": None,
                    "significant": None, "agencies": [], "effective": None, "commentsClose": None,
                    "url": link, "pdf": None, "routine": False, "source": "press_rss"})
    return out[:limit]


def run() -> dict:
    warnings: list[str] = []
    cfg = load_pipeline_config().get("executive") or {}
    people = (load_config("executive.yaml").get("people") or [])
    days = int(cfg.get("days", 90))
    since = (date.today() - timedelta(days=days)).isoformat()
    gap = float(cfg.get("min_interval_seconds", 1.0))
    pres_types = cfg.get("presidential_types") or ["executive_order", "memorandum", "proclamation"]
    dept_types = cfg.get("department_types") or ["RULE", "PRORULE"]
    words = cfg.get("notice_keywords") or []
    summary_n = int(cfg.get("summary_items", 6))
    routine = tuple(w.lower() for w in cfg.get("routine_title_prefixes") or [])
    summary = []
    total = 0
    failed = 0
    asked = 0

    for person in people:
        pid = person["id"]
        searches: list[dict] = []
        items: list[dict] = []
        notes: list[str] = []
        err = None
        asked += bool(person.get("federal_register_president") or person.get("federal_register_agency"))
        try:
            if person.get("federal_register_president"):
                res, human = fr_search({"type": ["PRESDOCU"], "president": person["federal_register_president"],
                                        "presidential_document_type": pres_types,
                                        "publication_date][gte": since}, gap)
                items += [to_item(d, routine) for d in res]
                searches.append({"label": "Presidential documents", "url": human})
            elif person.get("federal_register_agency"):
                slug = person["federal_register_agency"]
                res, human = fr_search({"agencies": [slug], "type": dept_types, "publication_date][gte": since}, gap)
                items += [to_item(d, routine) for d in res]
                searches.append({"label": "Final and proposed rules", "url": human})
                res, human = fr_search({"agencies": [slug], "type": ["NOTICE"], "publication_date][gte": since}, gap)
                kept = [d for d in res if keep_notice(d, words)]
                items += [to_item(d, routine) for d in kept]
                searches.append({"label": f"Notices ({len(kept)} of {len(res)} kept: significant or keyword match)", "url": human})
            else:
                notes.append("No Federal Register agency for this office, so no documents are collected.")
            if person.get("press_rss"):
                try:
                    items += press_items(person["press_rss"], int(cfg.get("press_items", 30)), since)
                    searches.append({"label": "Press releases (RSS)", "url": person["press_rss"]})
                except Exception as e:  # a press feed must not sink the Federal Register part
                    warnings.append(f"{pid}: press feed failed ({str(e)[:120]})")
            else:
                notes.append("No press-release feed confirmed for this department yet (config/executive.yaml -> press_rss).")
        except Exception as e:
            failed += 1
            err = str(e)[:300]
            warnings.append(f"{pid}: Federal Register request failed ({err[:150]})")

        path = DATA_DIR / "executive" / f"{pid}.json"
        if err and path.exists():
            # Keep yesterday's file rather than writing an empty one.
            old = json.loads(path.read_text(encoding="utf-8"))
            summary.append({"id": pid, "name": old.get("name"), "title": old.get("title"),
                            "department": old.get("department"), "counts": old.get("counts") or {},
                            "total": len(old.get("items") or []), "searches": old.get("searches") or [],
                            "latest": [i for i in old.get("items") or [] if not i.get("routine")][:summary_n],
                            "routine": old.get("routine"), "stale": True, "asOf": old.get("generated")})
            continue
        seen = set()
        uniq = []
        for it in sorted(items, key=lambda r: (r.get("date") or "", r.get("id") or ""), reverse=True):
            if it["id"] in seen:
                continue
            seen.add(it["id"])
            uniq.append(it)
        counts: dict[str, int] = {}
        for it in uniq:
            counts[it["kind"]] = counts.get(it["kind"], 0) + 1
        n_routine = sum(1 for it in uniq if it.get("routine"))
        total += len(uniq)
        write_json(f"executive/{pid}.json", {
            "id": pid, "name": person.get("name"), "title": person.get("title"),
            "department": person.get("department"),
            "generated": now_iso(), "since": since, "days": days,
            "agency": person.get("federal_register_agency"),
            "agencyUrl": f"https://www.federalregister.gov/agencies/{person['federal_register_agency']}"
                         if person.get("federal_register_agency") else None,
            "counts": counts, "routine": n_routine, "searches": searches, "notes": notes, "error": err,
            "items": uniq,
        })
        summary.append({"id": pid, "name": person.get("name"), "title": person.get("title"),
                        "department": person.get("department"), "counts": counts, "total": len(uniq),
                        "routine": n_routine, "searches": searches,
                        "latest": [it for it in uniq if not it.get("routine")][:summary_n]})

    write_json("executive/summary.json", {
        "generated": now_iso(), "since": since, "days": days,
        "source": "https://www.federalregister.gov/developers/documentation/api/v1",
        "kinds": KIND_TEXT,
        "people": summary,
    })
    print(f"    {total} documents for {len(summary)} people; {failed} failed", flush=True)
    # Some offices (the Vice President) have nothing to look up, so compare with those that do.
    if failed and failed >= asked:
        raise RuntimeError(f"Every Federal Register request failed; older data kept. First problem: {warnings[0]}")
    return {"items": total, "warnings": warnings}
