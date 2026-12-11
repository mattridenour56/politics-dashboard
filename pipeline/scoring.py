"""Meter math. Every weight, threshold and cap comes from config/scoring.yaml.

Each meter function takes small, plain inputs (so tests can feed made-up data) and returns:
    {
      "score": 0-100 float rounded to 1 decimal, or None when there is not enough data,
      "band": "good" | "fair" | "poor" | None,
      "explanation": one plain-English line,
      "inputs": the numbers used, so the site can show "why",
      "enoughData": bool,
    }
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Iterable

import yaml

from common import CONFIG_DIR


def load_scoring_config(path=None) -> dict[str, Any]:
    with open(path or CONFIG_DIR / "scoring.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def band(score: float | None, cfg: dict) -> str | None:
    if score is None:
        return None
    b = cfg.get("bands", {})
    if score >= b.get("good", 70):
        return "good"
    if score >= b.get("fair", 40):
        return "fair"
    return "poor"


def normalized(weights: dict[str, float]) -> dict[str, float]:
    """Rescale weights so they add up to 1.0 (as scoring.yaml promises)."""
    total = sum(w for w in weights.values() if w and w > 0)
    if total <= 0:
        return {k: 0.0 for k in weights}
    return {k: (w / total if w and w > 0 else 0.0) for k, w in weights.items()}


def _meter(score: float | None, cfg: dict, explanation: str, inputs: dict, enough: bool = True) -> dict:
    if score is not None:
        score = round(max(0.0, min(100.0, score)), 1)
    return {
        "score": score if enough else None,
        "band": band(score, cfg) if enough else None,
        "explanation": explanation,
        "inputs": inputs,
        "enoughData": enough,
    }


def _pct(n: float, d: float) -> float:
    return 100.0 * n / d if d else 0.0


# --------------------------------------------------------------------------- votes

def party_positions(positions: Iterable[tuple[str, str]]) -> dict[str, Any]:
    """From (party, code) pairs for one vote: each party's majority position and the yes share.

    Returns {"D": "Y"|"N"|None, "R": ..., "yesShare": float|None}. A party with a tie or no
    yes/no votes gets None.
    """
    counts: dict[str, dict[str, int]] = {}
    yes = no = 0
    for party, code in positions:
        if code not in ("Y", "N"):
            continue
        c = counts.setdefault(party, {"Y": 0, "N": 0})
        c[code] += 1
        yes += code == "Y"
        no += code == "N"
    out: dict[str, Any] = {"yesShare": (yes / (yes + no)) if (yes + no) else None}
    for party in ("D", "R"):
        c = counts.get(party, {"Y": 0, "N": 0})
        out[party] = "Y" if c["Y"] > c["N"] else "N" if c["N"] > c["Y"] else None
    return out


def in_window(day: str, today: date, window_days: int | None) -> bool:
    if not window_days:
        return True
    return date.fromisoformat(day) > today - timedelta(days=int(window_days))


def attendance(records: list[dict], cfg: dict, today: date, *, not_applicable: str | None = None) -> dict:
    """records: [{"date": "2026-01-06", "code": "Y"|"N"|"P"|"V"|"O"}] for votes held while in office."""
    c = cfg.get("attendance", {})
    if not_applicable:
        return _meter(None, cfg, not_applicable, {"votesHeld": 0, "votesCast": 0}, enough=False)
    window = c.get("window_days")
    rows = [r for r in records if in_window(r["date"], today, window)]
    counted = {"Y", "N", "O"} | ({"P"} if c.get("count_present_as_voting", True) else set())
    held = len(rows)
    cast = sum(1 for r in rows if r["code"] in counted)
    present = sum(1 for r in rows if r["code"] == "P")
    inputs = {"votesHeld": held, "votesCast": cast, "votesMissed": held - cast, "presentAnswers": present,
              "windowDays": window, "countPresentAsVoting": bool(c.get("count_present_as_voting", True)),
              "firstVote": min((r["date"] for r in rows), default=None), "lastVote": max((r["date"] for r in rows), default=None)}
    if held < int(c.get("min_votes_held", 20)):
        return _meter(None, cfg, f"Only {held} roll-call votes held while in office in the last {window} days; not enough data.",
                      inputs, enough=False)
    score = _pct(cast, held)
    return _meter(score, cfg, f"Voted in {cast} of {held} roll calls ({score:.1f}%) held in the last {window} days.", inputs)


def party_line(records: list[dict], cfg: dict, today: date, *, party_label: str = "their party") -> dict:
    """records: [{"date", "code", "party": "D"|"R", "positions": party_positions(...) for that vote}].

    Counts only the member's yes/no votes. With only_partisan_votes, a vote counts only when
    most Democrats and most Republicans voted opposite ways.
    """
    c = cfg.get("party_line", {})
    window = c.get("window_days")
    skip_above = c.get("skip_if_yes_share_above")
    counted = agreed = 0
    skipped_lopsided = skipped_bipartisan = 0
    for r in records:
        if r["code"] not in ("Y", "N") or not in_window(r["date"], today, window):
            continue
        pos = r["positions"]
        mine = pos.get(r["party"])
        if mine is None:
            continue
        other = pos.get("R" if r["party"] == "D" else "D")
        if skip_above is not None and pos.get("yesShare") is not None and pos["yesShare"] > float(skip_above):
            skipped_lopsided += 1
            continue
        if c.get("only_partisan_votes", True) and (other is None or other == mine):
            skipped_bipartisan += 1
            continue
        counted += 1
        agreed += r["code"] == mine
    inputs = {"votesCounted": counted, "votesWithParty": agreed, "votesAgainstParty": counted - agreed,
              "skippedLopsided": skipped_lopsided, "skippedNotPartisan": skipped_bipartisan, "windowDays": window,
              "comparedWith": party_label}
    if counted < int(c.get("min_votes", 20)):
        return _meter(None, cfg, f"Only {counted} party-split votes in the last {window} days; not enough data.", inputs, enough=False)
    score = _pct(agreed, counted)
    return _meter(score, cfg, f"Voted with {party_label} on {agreed} of {counted} party-split votes ({score:.1f}%).", inputs)


# --------------------------------------------------------------------------- bills

def is_commemorative(title: str | None, cfg: dict) -> bool:
    words = cfg.get("effectiveness", {}).get("commemorative_title_keywords") or []
    t = (title or "").lower()
    return any(w.lower() in t for w in words)


def effectiveness(sponsored: list[dict], cfg: dict) -> dict:
    """sponsored: [{"stage": "introduced"|..., "title": str}] for the member's own bills."""
    c = cfg.get("effectiveness", {})
    types = {t.upper() for t in c.get("bill_types") or []}
    bills = [b for b in sponsored if not types or (b.get("type") or "").upper() in types]
    points = c.get("stage_points", {})
    cw = float(c.get("commemorative_weight", 1.0))
    total_w = total_pts = 0.0
    past_committee = 0
    commemorative = 0
    by_stage: dict[str, int] = {}
    order = list(points)
    for b in bills:
        stage = b.get("stage") or "introduced"
        w = cw if is_commemorative(b.get("title"), cfg) else 1.0
        commemorative += w != 1.0
        total_w += w
        total_pts += w * float(points.get(stage, 0))
        by_stage[stage] = by_stage.get(stage, 0) + 1
        if "reported" in order and stage in order and order.index(stage) >= order.index("reported"):
            past_committee += 1
    full = float(c.get("full_score_points_per_bill", 2.0))
    inputs = {"billsIntroduced": len(bills), "advancedPastCommittee": past_committee, "byStage": by_stage,
              "commemorative": commemorative, "weightedPoints": round(total_pts, 2),
              "fullScorePointsPerBill": full, "billTypes": sorted(types)}
    if len(bills) < int(c.get("min_bills_sponsored", 3)):
        return _meter(None, cfg, f"Sponsored {len(bills)} bills this Congress; not enough to score.", inputs, enough=False)
    avg = total_pts / total_w if total_w else 0.0
    score = _pct(avg, full)
    return _meter(score, cfg, f"{past_committee} of {len(bills)} sponsored bills got out of committee; "
                              f"average {avg:.2f} progress points per bill ({full:g} = full score).", inputs)


def bipartisanship(my_bills_cosponsors: dict[str, int], my_cosponsored: dict[str, int], n_my_bills: int,
                   cfg: dict) -> dict:
    """
    my_bills_cosponsors: {"same": n, "other": n} cosponsors on bills the member sponsored.
    my_cosponsored:      {"same": n, "other": n} bills the member cosponsored, by sponsor's party.
    n_my_bills:          how many sponsored bills had at least one cosponsor.
    """
    c = cfg.get("bipartisanship", {})
    min_bills = int(c.get("min_bills", 5))
    target = float(c.get("target_share", 0.5)) or 0.5
    w = normalized(c.get("weights", {}))
    parts = {}
    a_total = my_bills_cosponsors.get("same", 0) + my_bills_cosponsors.get("other", 0)
    b_total = my_cosponsored.get("same", 0) + my_cosponsored.get("other", 0)
    if n_my_bills >= min_bills and a_total:
        parts["others_cosponsor_my_bills"] = my_bills_cosponsors.get("other", 0) / a_total
    if b_total >= min_bills:
        parts["i_cosponsor_their_bills"] = my_cosponsored.get("other", 0) / b_total
    inputs = {"myBillsWithCosponsors": n_my_bills, "cosponsorsOnMyBills": my_bills_cosponsors,
              "billsICosponsored": my_cosponsored, "targetShare": target,
              "shares": {k: round(v, 3) for k, v in parts.items()}}
    if not parts:
        return _meter(None, cfg, f"Fewer than {min_bills} bills to judge; not enough data.", inputs, enough=False)
    used_w = normalized({k: w.get(k, 0) for k in parts})
    score = 100.0 * sum(used_w[k] * min(1.0, v / target) for k, v in parts.items())
    bits = []
    if "others_cosponsor_my_bills" in parts:
        bits.append(f"{parts['others_cosponsor_my_bills'] * 100:.0f}% of cosponsors on their bills are from the other party")
    if "i_cosponsor_their_bills" in parts:
        bits.append(f"{parts['i_cosponsor_their_bills'] * 100:.0f}% of bills they cosponsor were written by the other party")
    inputs["weightsUsed"] = {k: round(v, 3) for k, v in used_w.items()}
    return _meter(score, cfg, "; ".join(bits) + f" ({target * 100:.0f}% counts as fully bipartisan).", inputs)
