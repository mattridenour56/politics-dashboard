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
        return _meter(None, cfg, f"Sponsored {len(bills)} bills; not enough to score.", inputs, enough=False)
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


# --------------------------------------------------------------------------- money

def _money_base(cyc: dict, share_base: str) -> float | None:
    """The amount shares are measured against for one cycle (None if unknown)."""
    v = cyc.get("receipts") if share_base == "receipts" else cyc.get("contributions")
    return float(v) if v is not None else None


def donor_shares(cyc: dict, share_base: str = "contributions") -> dict[str, float | None]:
    """Shares (0-1 of the base) used by the donor meter, from one cycle's money summary.

    cyc keys (dollars; None = unknown): receipts, contributions, individualUnitemized,
    individualItemized, pac, and homeStateItemizedShare (0-1: share of itemized individual
    money that came from the member's own state, from the FEC by-state totals).
    """
    base = _money_base(cyc, share_base)
    out: dict[str, float | None] = {"small_dollar_share": None, "pac_share": None,
                                    "home_state_share": None, "out_of_state_share": None}
    if not base or base <= 0:
        return out
    if cyc.get("individualUnitemized") is not None:
        out["small_dollar_share"] = cyc["individualUnitemized"] / base
    if cyc.get("pac") is not None:
        out["pac_share"] = cyc["pac"] / base
    home = cyc.get("homeStateItemizedShare")
    if home is not None and cyc.get("individualItemized") is not None:
        itemized = cyc["individualItemized"] / base
        out["home_state_share"] = itemized * home
        out["out_of_state_share"] = itemized * (1 - home)
    return out


def _combine_cycles(cycles: list[dict]) -> dict:
    """Add several cycles' dollar amounts; the home-state share is weighted by itemized money."""
    keys = ("receipts", "contributions", "individualUnitemized", "individualItemized", "pac")
    out: dict[str, Any] = {"cycle": "+".join(str(c.get("cycle")) for c in cycles)}
    for k in keys:
        vals = [c.get(k) for c in cycles]
        out[k] = None if any(v is None for v in vals) else sum(vals)
    homes = [(c.get("homeStateItemizedShare"), c.get("individualItemized") or 0) for c in cycles]
    if all(h is not None for h, _ in homes) and sum(w for _, w in homes) > 0:
        out["homeStateItemizedShare"] = sum(h * w for h, w in homes) / sum(w for _, w in homes)
    else:
        out["homeStateItemizedShare"] = None
    return out


def donor_sources(cycles: list[dict], cfg: dict) -> dict:
    """Donor-sources meter. cycles: per-cycle money summaries, newest first (see donor_shares)."""
    c = cfg.get("donor_sources", {})
    share_base = c.get("share_base", "contributions")
    min_base = float(c.get("min_receipts", 10000))
    n = max(1, int(c.get("cycles", 1)))
    rewards = {k: float(v) for k, v in (c.get("rewards") or {}).items()}
    penalties = {k: float(v) for k, v in (c.get("penalties") or {}).items()}
    caps = {k: float(v) for k, v in (c.get("caps") or {}).items()}
    floor, ceiling = float(c.get("floor", -0.3)), float(c.get("ceiling", 0.4))
    cycles = [x for x in cycles if x]
    if not cycles:
        return _meter(None, cfg, "No campaign-finance data found for this member.", {}, enough=False)

    chosen = _combine_cycles(cycles[:n]) if n > 1 else cycles[0]
    used_fallback = False
    if (_money_base(chosen, share_base) or 0) < min_base and n == 1 and c.get("fallback_to_previous_cycle", True) \
            and len(cycles) > 1 and (_money_base(cycles[1], share_base) or 0) >= min_base:
        chosen, used_fallback = cycles[1], True
    base = _money_base(chosen, share_base)
    shares = donor_shares(chosen, share_base)
    inputs: dict[str, Any] = {
        "cycle": chosen.get("cycle"), "shareBase": share_base, "baseDollars": round(base) if base is not None else None,
        "shares": {k: (round(v, 3) if v is not None else None) for k, v in shares.items()},
        "rewardWeights": rewards, "penaltyWeights": penalties, "floor": floor, "ceiling": ceiling,
    }
    if used_fallback:
        inputs["note"] = "The current cycle has too little money so far; the previous cycle is scored."
    if base is None or base < min_base:
        return _meter(None, cfg, f"Less than ${min_base:,.0f} raised in the cycle scored; not enough data.", inputs, enough=False)
    missing = [k for k in (*rewards, *penalties) if shares.get(k) is None]
    if missing:
        inputs["missing"] = missing
        return _meter(None, cfg, "Some money details are missing from the FEC (" + ", ".join(missing).replace("_", " ")
                      + "); not scored.", inputs, enough=False)
    capped = {k: min(v, caps.get(k, 1.0)) for k, v in shares.items() if v is not None}
    raw = sum(w * capped[k] for k, w in rewards.items()) - sum(w * capped[k] for k, w in penalties.items())
    inputs["raw"] = round(raw, 4)
    score = 100.0 * (raw - floor) / (ceiling - floor) if ceiling != floor else 0.0
    pct = lambda k: f"{shares[k] * 100:.0f}%"  # noqa: E731
    base_word = "money given directly to the campaign" if share_base == "contributions" else "all money received"
    expl = (f"Of {base_word} in {chosen.get('cycle')}: {pct('small_dollar_share')} small gifts under $200, "
            f"{pct('home_state_share')} larger gifts from home-state donors, {pct('out_of_state_share')} from "
            f"out-of-state donors, {pct('pac_share')} from PACs.")
    return _meter(score, cfg, expl, inputs)


# --------------------------------------------------------------------------- promises

def _months_between(a: date, b: date) -> float:
    return (b - a).days / 30.44


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat(str(text)[:10]) if text else None
    except ValueError:
        return None


def from_previous_congress(meter: dict, name: str, congress: int, note: str) -> dict:
    """Label a meter that was worked out from the Congress that just ended."""
    text = meter["explanation"]
    return {**meter, "explanation": f"In the {name} Congress: {text[0].lower() + text[1:]} {note}".strip(),
            "inputs": {"congress": congress, **meter["inputs"]}}


def promise_adherence(promises: list[dict], cfg: dict, today: date, term_start: str | None = None) -> dict:
    """Average points of each promise's latest status (ai/promises/{id}.json -> promises).

    A promise counts when it has at least one progress entry. Its `status` is the latest
    entry's status; `snapshotDate` (when the campaign page was archived) dates it for the
    stale rule. `term_start` (their current term) is needed for the new-term rule: silence
    on a promise from the campaign just won is not counted until the term is old enough.
    """
    c = cfg.get("promise_adherence", {})
    points = c.get("status_points", {})
    labels = c.get("status_labels", {})
    stale_m = c.get("stale_after_months")
    stale_pts = float(c.get("stale_points", points.get("no_visible_action", 0)))
    counts = {k: 0 for k in points}
    total, n, stale, too_new = 0.0, 0, 0, 0
    start = _day(term_start)
    new_term = start is not None and (today - start).days < int(c.get("new_term_grace_days", 0))
    campaign_from = start - timedelta(days=int(c.get("new_term_campaign_days", 730))) if start else None
    for p in promises:
        st = p.get("status")
        if not p.get("progress") or st not in points:
            continue
        pts = float(points[st])
        made = p.get("snapshotDate")
        if new_term and st == "no_visible_action" and (_day(made) or date.min) > campaign_from:
            too_new += 1
            continue
        if st == "no_visible_action" and stale_m is not None and made:
            try:
                if _months_between(date.fromisoformat(made[:10]), today) > float(stale_m):
                    pts, stale = stale_pts, stale + 1
            except ValueError:
                pass
        counts[st] += 1
        total += pts
        n += 1
    inputs = {"promises": n, "byStatus": counts, "stale": stale, "statusPoints": points,
              "staleAfterMonths": stale_m, "stalePoints": stale_pts}
    if too_new:
        inputs["tooNewToJudge"] = too_new
    min_n = int(c.get("min_promises", 3))
    if n < min_n:
        msg = ("No campaign promises reviewed yet." if n == 0 else
               f"Only {n} promise{'s' if n != 1 else ''} on record (need {min_n}); not enough data.")
        if too_new:
            msg = (f"Their term has just begun: {too_new} campaign promise{'s are' if too_new != 1 else ' is'} on record "
                   "with no action yet, and it is too early to count that against them.")
        return _meter(None, cfg, msg, inputs, enough=False)
    score = 100.0 * total / n
    parts = ", ".join(f"{counts[k]} {labels.get(k, k).lower()}" for k in points if counts[k])
    expl = f"{n} promises tracked: {parts}. Average {score:.0f} of 100 points"
    expl += f" ({stale} long-silent promise{'s' if stale != 1 else ''} count for less)." if stale else "."
    return _meter(score, cfg, expl, inputs)


# --------------------------------------------------------------------------- issue allies

def alignment(votes_pro: int, votes_cast: int, bills_pro: int, bills_all: int, caucus_pro: int, caucus_all: int,
              cfg: dict) -> dict:
    """Alignment of one member with one issue's `pro_means` direction (0-100, neutral)."""
    a = cfg.get("allies", {}).get("alignment", {})
    w = a.get("weights", {})
    parts = {"votes": (votes_pro, votes_cast), "cosponsorships": (bills_pro, bills_all), "caucuses": (caucus_pro, caucus_all)}
    use = {k: float(w.get(k, 0)) for k, (_, d) in parts.items() if d > 0}
    inputs = {"votes": {"pro": votes_pro, "cast": votes_cast}, "cosponsorships": {"pro": bills_pro, "all": bills_all},
              "caucuses": {"pro": caucus_pro, "all": caucus_all}, "weights": w}
    items = votes_cast + bills_all + caucus_all
    min_items = int(a.get("min_items", 2))
    if items < min_items or not use:
        return _meter(None, cfg, f"Only {items} counted action{'s' if items != 1 else ''} on this issue; not enough data.",
                      inputs, enough=False)
    nw = normalized(use)
    score = 100.0 * sum(nw[k] * parts[k][0] / parts[k][1] for k in nw)
    bits = []
    if votes_cast:
        bits.append(f"{votes_pro} of {votes_cast} issue votes on the pro side")
    if bills_all:
        bits.append(f"{bills_pro} of {bills_all} issue bills (co)sponsored are pro")
    if caucus_all:
        bits.append(f"{caucus_pro} of {caucus_all} issue caucuses are pro")
    m = _meter(score, cfg, "; ".join(bits) + ".", inputs)
    m["band"] = None  # a direction, not good or bad
    return m


def ally_score(agree: int, my_votes: int, shared_bills: int, my_bills: int, shared_caucuses: int, my_caucuses: int,
               cfg: dict) -> float | None:
    """How closely another member works with this one on an issue (0-100), or None if too little shared."""
    al = cfg.get("allies", {})
    if agree + shared_bills + shared_caucuses < int(al.get("min_shared_items", 3)):
        return None
    w = al.get("weights", {})
    parts = {"shared_votes": (agree, my_votes), "shared_cosponsorships": (shared_bills, my_bills),
             "shared_caucuses": (shared_caucuses, my_caucuses)}
    use = {k: float(w.get(k, 0)) for k, (_, d) in parts.items() if d > 0}
    if not use:
        return None
    nw = normalized(use)
    return round(100.0 * sum(nw[k] * parts[k][0] / parts[k][1] for k in nw), 1)
