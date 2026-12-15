"""Campaign money from the FEC (OpenFEC API), for every member of Congress.

Weekly (see .github/workflows/money.yml); not part of the nightly run. Run by hand with
    python pipeline/run_all.py --only money --only meters

Reads:  index.json, people/{id}.json (ids.fec), config/pipeline.yaml (fec_api, money).
Writes (shapes in docs/DATA.md):
  - money/{id}.json      everything for one member (loaded on demand by the site)
  - people/{id}.json     adds a small "money" summary section
  - index.json           adds a compact "money" field per row, for sorting
The donor meter itself is computed by the meters step from these files.

Resumable: each member's file records when it was fetched. A run refreshes the stalest members
first and stops at the time/request budget or when the FEC rate limit is hit; the next run
picks up where it left off. Raw answers are cached in .cache/ so a resumed run doesn't re-ask.
The key travels only in the X-Api-Key header, never in a URL.
"""
from __future__ import annotations

import json
import os
import time
from urllib.parse import quote_plus
from datetime import datetime, timedelta, timezone
from typing import Any

from common import CACHE_DIR, env_key, http_get, load_pipeline_config, now_iso, read_json, write_json

NAME = "money"
RUN_BY_DEFAULT = False   # weekly workflow only; run_all.py skips it unless named with --only

API = "https://api.open.fec.gov/v1/"
FEC = "https://www.fec.gov/data/"
SITE_REPO = "https://github.com/mattridenour56/politics-dashboard/blob/main/"

SIZE_LABELS = {0: "Under $200", 200: "$200–$499", 500: "$500–$999", 1000: "$1,000–$1,999", 2000: "$2,000 and up"}
# FEC committee designations and types, in plain words (FEC code lists).
DESIGNATION = {"P": "candidate's campaign", "A": "candidate's other campaign committee", "J": "joint fundraising committee",
               "D": "leadership PAC", "U": "PAC", "B": "lobbyist/registrant PAC"}
PARTY_TYPES = {"X", "Y", "Z"}
SUPER_PAC_TYPES = {"O", "U"}


class RateLimited(Exception):
    """The FEC kept saying "too many requests"; stop this run and resume next time."""


class Budget(Exception):
    """This run's time or request budget is spent."""


def current_cycle(today: datetime) -> int:
    """FEC two-year cycles end in even years: Dec 2026 -> 2026, Jan 2027 -> 2028."""
    return today.year if today.year % 2 == 0 else today.year + 1


class Fec:
    def __init__(self, cfg: dict, mcfg: dict):
        self.key = env_key("FEC_API_KEY")
        if not self.key:
            raise RuntimeError("FEC_API_KEY is not set")
        self.cfg = cfg
        self.requests = 0
        self.started = time.time()
        self.max_requests = int(mcfg.get("max_requests_per_run", 12000))
        minutes = os.environ.get("MONEY_MAX_MINUTES") or mcfg.get("max_minutes_per_run", 280)
        self.max_seconds = float(minutes) * 60
        self.long = float(cfg.get("cache_hours_previous_cycle", 2160))
        self.stable = float(cfg.get("cache_hours_stable", 720))
        # Committee id -> plain label ("PAC", "party committee", ...), kept between runs.
        self.kinds_path = CACHE_DIR / "fec_committee_kinds.json"
        try:
            self.kinds: dict[str, str] = json.loads(self.kinds_path.read_text())
        except (OSError, ValueError):
            self.kinds = {}

    def save_kinds(self) -> None:
        self.kinds_path.parent.mkdir(parents=True, exist_ok=True)
        self.kinds_path.write_text(json.dumps(self.kinds, sort_keys=True))

    def check_budget(self) -> None:
        if self.requests >= self.max_requests or time.time() - self.started > self.max_seconds:
            raise Budget()

    def get(self, path: str, params: list[tuple[str, Any]] | dict[str, Any], cache_hours: float | None = None) -> dict:
        """GET one API page. params may repeat keys (e.g. two cycles) as a list of pairs.
        cache_hours overrides the default cache age (longer for answers that rarely change)."""
        self.check_budget()
        c = self.cfg
        pairs = list(params.items()) if isinstance(params, dict) else list(params)
        # requests accepts a list of pairs for repeated keys; the cache key needs a dict, so fold.
        folded: dict[str, Any] = {}
        for k, v in pairs:
            folded.setdefault(k, []).append(v)
        flat = {k: (v[0] if len(v) == 1 else v) for k, v in folded.items()}
        for attempt in range(int(c.get("max_rate_limit_retries", 4)) + 1):
            resp = http_get(API + path.lstrip("/"), params=flat, headers={"X-Api-Key": self.key},
                            min_interval=float(c.get("min_interval_seconds", 1.1)),
                            cache_hours=cache_hours if cache_hours is not None else float(c.get("cache_hours", 144)),
                            allow_status=(429,))
            if isinstance(resp, bytes):          # served from cache: costs no request
                return json.loads(resp)
            self.requests += 1
            if resp.status_code == 429:
                time.sleep(float(c.get("pause_seconds", 65)))
                continue
            remaining = resp.headers.get("X-RateLimit-Remaining")
            if remaining is not None and remaining.isdigit() and int(remaining) < int(c.get("pause_when_remaining_below", 5)):
                time.sleep(float(c.get("pause_seconds", 65)))
            return resp.json()
        raise RateLimited()

    def all_pages(self, path: str, params: list[tuple[str, Any]], max_pages: int = 5) -> list[dict]:
        out: list[dict] = []
        for page in range(1, max_pages + 1):
            d = self.get(path, [*params, ("page", page)])
            out.extend(d.get("results") or [])
            if page >= (d.get("pagination") or {}).get("pages", 1):
                break
        return out


# --------------------------------------------------------------------------- helpers

def _num(v: Any) -> float | None:
    return round(float(v), 2) if v is not None else None


def _pct(n: float | None, d: float | None) -> float | None:
    return round(100.0 * n / d, 1) if n is not None and d else None


def _pick_candidate(fec: Fec, ids: list[str], chamber: str) -> tuple[str | None, str | None]:
    """The FEC candidate ID for the member's current office (H... for House, S... for Senate)."""
    prefix = "S" if chamber == "senate" else "H"
    mine = [i for i in ids if i.upper().startswith(prefix)]
    if not mine:
        return None, f"No {'Senate' if prefix == 'S' else 'House'} FEC candidate ID in the roster (ids: {', '.join(ids) or 'none'})."
    if len(mine) == 1:
        return mine[0], None
    rows = fec.get("candidates/", [*(("candidate_id", i) for i in mine), ("per_page", 20)], cache_hours=fec.stable).get("results") or []
    rows.sort(key=lambda r: (max(r.get("cycles") or [0]), r.get("last_file_date") or ""), reverse=True)
    return (rows[0]["candidate_id"] if rows else mine[0]), None


def _principal_committee(fec: Fec, cand: str, cycles: list[int]) -> dict | None:
    for cyc in cycles:
        rows = fec.get(f"candidate/{cand}/committees/", {"designation": "P", "cycle": cyc, "per_page": 20},
                       cache_hours=fec.stable).get("results") or []
        if rows:
            rows.sort(key=lambda r: r.get("last_file_date") or "", reverse=True)
            return rows[0]
    return None


# Platforms that pass individual donors' gifts along to campaigns (not PACs giving their own money).
CONDUITS = ("ACTBLUE", "WINRED")


def _committee_label(row: dict) -> str:
    t, d = row.get("committee_type"), row.get("designation")
    if any((row.get("name") or "").upper().startswith(c) for c in CONDUITS):
        return "conduit (passes along individual gifts)"
    if t in PARTY_TYPES:
        return "party committee"
    if d in DESIGNATION and d != "U":
        return DESIGNATION[d]
    if t in SUPER_PAC_TYPES:
        return "super PAC"
    if t in ("H", "S", "P"):
        return "candidate committee"
    return "PAC"


# --------------------------------------------------------------------------- one member

def fetch_member(fec: Fec, person: dict, cycles: list[int], mcfg: dict) -> dict:
    pid, chamber, home = person["id"], person["chamber"], person.get("state")
    top_n = int(mcfg.get("top_n", 10))
    placeholders = {s.upper() for s in mcfg.get("employer_placeholders") or []}
    notes: list[str] = []
    out: dict[str, Any] = {"id": pid, "fetched": now_iso(), "cycles": cycles, "homeState": home, "candidate": None,
                           "committee": None, "byCycle": {}, "outside": None, "summary": None, "notes": notes,
                           "sources": {"api": "https://api.open.fec.gov/developers/", "fec": FEC}}
    cand, why = _pick_candidate(fec, (person.get("ids") or {}).get("fec") or [], chamber)
    if not cand:
        notes.append(why)
        return out
    out["candidate"] = {"id": cand, "url": f"{FEC}candidate/{cand}/"}
    com = _principal_committee(fec, cand, cycles)
    if not com:
        # e.g. a House member now running for the Senate: their active campaign is under the other ID.
        for other in [i for i in (person.get("ids") or {}).get("fec") or [] if i != cand]:
            com = _principal_committee(fec, other, cycles)
            if com:
                notes.append(f"No campaign committee under {cand} (their current seat); using the committee of their "
                             f"other FEC candidacy {other}.")
                cand = other
                out["candidate"] = {"id": cand, "url": f"{FEC}candidate/{cand}/"}
                break
    if not com:
        notes.append(f"The FEC lists no principal campaign committee for {cand} in {cycles[0]} or {cycles[1]}.")
        return out
    cid = com["committee_id"]
    out["committee"] = {"id": cid, "name": com.get("name"), "url": f"{FEC}committee/{cid}/",
                        "lastFiled": com.get("last_file_date")}
    cyc_params = [("cycle", c) for c in cycles]

    # 1. totals (both cycles in one call)
    totals = {r["cycle"]: r for r in fec.get(f"committee/{cid}/totals/", [*cyc_params, ("per_page", 10)]).get("results") or []}
    # 2. by size
    sizes: dict[int, list] = {}
    for r in fec.get("schedules/schedule_a/by_size/", [("committee_id", cid), *cyc_params, ("per_page", 20)]).get("results") or []:
        sizes.setdefault(r["cycle"], []).append(r)
    # 3. by state
    states: dict[int, list] = {}
    for r in fec.all_pages("schedules/schedule_a/by_state/", [("committee_id", cid), *cyc_params, ("per_page", 100)]):
        states.setdefault(r["cycle"], []).append(r)

    for cyc in cycles:
        t = totals.get(cyc)
        sec: dict[str, Any] = {"cycle": cyc, "totals": None, "bySize": None, "byState": None,
                               "topEmployers": None, "topCommittees": None,
                               "links": {"committee": f"{FEC}committee/{cid}/?cycle={cyc}",
                                         "raising": f"{FEC}committee/{cid}/?tab=raising&cycle={cyc}"}}
        out["byCycle"][str(cyc)] = sec
        if not t:
            notes.append(f"No FEC totals for {cyc} yet.")
            continue
        self_fund = (t.get("candidate_contribution") or 0) + (t.get("loans_made_by_candidate") or 0)
        sec["totals"] = {
            "receipts": _num(t.get("receipts")),
            "contributions": _num(t.get("contributions")),
            "individualItemized": _num(t.get("individual_itemized_contributions")),
            "individualUnitemized": _num(t.get("individual_unitemized_contributions")),
            "pac": _num(t.get("other_political_committee_contributions")),
            "party": _num(t.get("political_party_committee_contributions")),
            "candidateSelfFunding": _num(self_fund),
            "candidateContributions": _num(t.get("candidate_contribution")),
            "candidateLoans": _num(t.get("loans_made_by_candidate")),
            "transfersFromAuthorized": _num(t.get("transfers_from_other_authorized_committee")),
            "otherReceipts": _num(t.get("other_receipts")),
            "disbursements": _num(t.get("disbursements")),
            "cashOnHand": _num(t.get("last_cash_on_hand_end_period")),
            "debts": _num(t.get("last_debts_owed_by_committee")),
            "coverageStart": (t.get("coverage_start_date") or "")[:10] or None,
            "coverageEnd": (t.get("coverage_end_date") or "")[:10] or None,
            "lastReport": t.get("last_report_type_full"),
        }
        rows = sizes.get(cyc)
        if rows:
            sec["bySize"] = [{"size": r["size"], "label": SIZE_LABELS.get(r["size"], str(r["size"])),
                              "total": _num(r.get("total")), "count": r.get("count")}
                             for r in sorted(rows, key=lambda r: r["size"])]
        rows = states.get(cyc)
        if rows:
            total = sum(r.get("total") or 0 for r in rows)
            home_t = sum(r.get("total") or 0 for r in rows if r.get("state") == home)
            sec["byState"] = {
                "itemizedTotal": _num(total), "homeState": home, "home": _num(home_t), "outOfState": _num(total - home_t),
                "homePct": _pct(home_t, total),
                "top": [{"state": r.get("state"), "total": _num(r.get("total")), "count": r.get("count"),
                         "url": f"{FEC}receipts/individual-contributions/?committee_id={cid}&two_year_transaction_period={cyc}&contributor_state={r.get('state')}"}
                        for r in sorted(rows, key=lambda r: -(r.get("total") or 0))[:top_n]],
                "note": "Itemized individual gifts only (over $200 in the cycle); small unitemized gifts have no address.",
            }
        # 4a. top employers of individual donors (one call per cycle)
        old = None if cyc == cycles[0] else fec.long     # the previous cycle is closed; ask rarely
        emp = fec.get("schedules/schedule_a/by_employer/", {"committee_id": cid, "cycle": cyc, "sort": "-total", "per_page": 40},
                      cache_hours=old).get("results") or []
        emp = [r for r in emp if (r.get("employer") or "").strip().upper().rstrip(".") not in placeholders and (r.get("employer") or "").strip()]
        sec["topEmployers"] = [{"name": r["employer"], "total": _num(r.get("total")), "count": r.get("count"),
                                "url": f"{FEC}receipts/individual-contributions/?committee_id={cid}&two_year_transaction_period={cyc}"
                                       f"&contributor_employer={quote_plus(r['employer'])}"}
                               for r in emp[:top_n]]
        # 4b. top committees giving to the campaign (their reported disbursements to it)
        rec = fec.get("schedules/schedule_b/by_recipient_id/", {"recipient_id": cid, "cycle": cyc, "sort": "-total", "per_page": top_n + 5},
                      cache_hours=old).get("results") or []
        sec["topCommittees"] = [{"id": r["committee_id"], "name": r.get("committee_name"), "total": _num(r.get("total")),
                                 "count": r.get("count"), "kind": None, "url": f"{FEC}committee/{r['committee_id']}/"}
                                for r in rec if (r.get("total") or 0) > 0][:top_n]

    # 4c. what kind of committee each top giver is (one call for all of them)
    ids = sorted({c["id"] for s in out["byCycle"].values() for c in (s.get("topCommittees") or [])})
    unknown = [i for i in ids if i not in fec.kinds]
    if unknown:
        for r in fec.get("committees/", [*(("committee_id", i) for i in unknown[:50]), ("per_page", 60)]).get("results") or []:
            fec.kinds[r["committee_id"]] = _committee_label(r)
    for s in out["byCycle"].values():
        for c in s.get("topCommittees") or []:
            c["kind"] = fec.kinds.get(c["id"])

    # 5. leadership PACs and outside spending
    lead = fec.get("committees/", {"sponsor_candidate_id": cand, "per_page": 20}, cache_hours=fec.stable).get("results") or []
    ie_rows = fec.all_pages("schedules/schedule_e/by_candidate/", [("candidate_id", cand), *cyc_params, ("per_page", 100)], max_pages=3)
    ie: dict[str, Any] = {}
    for cyc in cycles:
        rows = [r for r in ie_rows if r.get("cycle") == cyc]
        sup = [r for r in rows if r.get("support_oppose_indicator") == "S"]
        opp = [r for r in rows if r.get("support_oppose_indicator") == "O"]
        item = lambda r: {"id": r.get("committee_id"), "name": r.get("committee_name"), "total": _num(r.get("total")),  # noqa: E731
                          "url": f"{FEC}committee/{r.get('committee_id')}/"}
        ie[str(cyc)] = {
            "support": _num(sum(r.get("total") or 0 for r in sup)), "oppose": _num(sum(r.get("total") or 0 for r in opp)),
            "topSupport": [item(r) for r in sorted(sup, key=lambda r: -(r.get("total") or 0))[:top_n]],
            "topOppose": [item(r) for r in sorted(opp, key=lambda r: -(r.get("total") or 0))[:top_n]],
            "url": f"{FEC}independent-expenditures/?candidate_id={cand}&cycle={cyc}&is_notice=false",
        }
    out["outside"] = {
        "leadershipPacs": [{"id": r["committee_id"], "name": r.get("name"), "designation": r.get("designation_full"),
                            "url": f"{FEC}committee/{r['committee_id']}/"} for r in lead],
        "independentExpenditures": ie,
        "note": "Independent expenditures are money spent by outside groups (often super PACs) to support or oppose "
                "the member, without coordinating with the campaign.",
    }
    out["summary"] = summarize(out, cycles)
    return out


def summarize(m: dict, cycles: list[int]) -> dict | None:
    """Small summary for person files and index.json: the newest cycle with totals."""
    for cyc in cycles:
        sec = (m.get("byCycle") or {}).get(str(cyc)) or {}
        t = sec.get("totals")
        if not t:
            continue
        base = t.get("contributions")
        bs = sec.get("byState") or {}
        return {
            "cycle": cyc,
            "raised": t.get("receipts"),
            "contributions": base,
            "smallDollarPct": _pct(t.get("individualUnitemized"), base),
            "pacPct": _pct(t.get("pac"), base),
            "homeStatePct": bs.get("homePct"),
            "cashOnHand": t.get("cashOnHand"),
            "coverageEnd": t.get("coverageEnd"),
            "note": "Percentages are of money given directly to the campaign (contributions); "
                    "home-state % is of itemized individual money.",
        }
    return None


# --------------------------------------------------------------------------- run

def _stale(m: dict | None, days: float, cycles: list[int]) -> bool:
    if not m or not m.get("fetched") or m.get("cycles") != cycles:
        return True
    if not m.get("summary") and m.get("candidate"):
        return True     # no totals yet (e.g. a brand-new campaign): cheap to ask again every run
    when = datetime.fromisoformat(m["fetched"].replace("Z", "+00:00"))
    return datetime.now(timezone.utc) - when > timedelta(days=days)


def run() -> dict:
    pcfg = load_pipeline_config()
    mcfg = pcfg.get("money", {})
    fec = Fec(pcfg.get("fec_api", {}), mcfg)
    now = datetime.now(timezone.utc)
    cur = current_cycle(now)
    cycles = [cur, cur - 2]
    warnings: list[str] = []
    index = read_json("index.json", default={}) or {}
    members = [p for p in index.get("people", []) if p["chamber"] in ("house", "senate")]
    existing = {p["id"]: read_json(f"money/{p['id']}.json", default=None) for p in members}
    todo = [p for p in members if _stale(existing[p["id"]], float(mcfg.get("refresh_days", 6)), cycles)]
    todo.sort(key=lambda p: (existing[p["id"]] or {}).get("fetched") or "")   # never-fetched first, then oldest
    print(f"    {len(todo)} of {len(members)} members need a refresh (cycles {cycles})", flush=True)

    done = 0
    stopped = None
    for p in todo:
        person = read_json(f"people/{p['id']}.json", default=None) or {}
        try:
            m = fetch_member(fec, {**p, **person}, cycles, mcfg)
        except Budget:
            stopped = f"Stopped at this run's budget ({fec.requests} requests); {len(todo) - done} members wait for the next run."
            break
        except RateLimited:
            stopped = f"FEC rate limit kept refusing; {len(todo) - done} members wait for the next run."
            break
        except Exception as e:  # one member's odd data must not stop the rest
            warnings.append(f"{p['id']}: {type(e).__name__}: {str(e)[:200]}")
            continue
        m["generated"] = now_iso()
        write_json(f"money/{p['id']}.json", m)
        fec.save_kinds()
        existing[p["id"]] = m
        done += 1
        if done % 25 == 0:
            print(f"    {done}/{len(todo)} done, {fec.requests} requests", flush=True)
    if stopped:
        warnings.insert(0, stopped)

    # Summaries into person files and index.json (cheap; covers members fetched in earlier runs too).
    with_money = 0
    for p in index.get("people", []):
        m = existing.get(p["id"])
        summary = (m or {}).get("summary")
        if p["chamber"] in ("house", "senate"):
            p["money"] = ({"cycle": summary["cycle"], "raised": round(summary["raised"]) if summary["raised"] is not None else None,
                           "small": summary["smallDollarPct"], "home": summary["homeStatePct"], "pac": summary["pacPct"]}
                          if summary else None)
            person = read_json(f"people/{p['id']}.json", default=None)
            if person is not None:
                person["money"] = ({**summary, "source": f"data/money/{p['id']}.json",
                                    "committee": (m or {}).get("committee"), "fetched": (m or {}).get("fetched")}
                                   if summary else ({"cycle": None, "notes": (m or {}).get("notes") or [], "source": None} if m else None))
                write_json(f"people/{p['id']}.json", person)
            with_money += summary is not None
    write_json("index.json", index, compact=True)
    no_data = [p["id"] for p in members if existing.get(p["id"]) and not existing[p["id"]].get("summary")]
    if no_data:
        warnings.append(f"{len(no_data)} members have no FEC totals (see notes in their money files): {', '.join(no_data[:20])}"
                        + (" …" if len(no_data) > 20 else ""))
    print(f"    refreshed {done}, {with_money} members have money totals, {fec.requests} FEC requests", flush=True)
    return {"items": with_money, "warnings": warnings}
