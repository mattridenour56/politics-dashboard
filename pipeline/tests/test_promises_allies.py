"""Unit tests for the Phase 7 math: promise adherence, issue alignment and allies (made-up inputs)."""
from datetime import date

import allies
import scoring

TODAY = date(2026, 12, 18)
CFG = {
    "bands": {"good": 70, "fair": 40},
    "promise_adherence": {
        "min_promises": 3,
        "status_points": {"kept": 1.0, "making_progress": 0.7, "no_visible_action": 0.3, "moved_against": 0.0, "broken": 0.0},
        "status_labels": {"kept": "Kept", "making_progress": "Making progress", "no_visible_action": "No visible action",
                          "moved_against": "Moved against", "broken": "Broken"},
        "stale_after_months": 24, "stale_points": 0.15,
    },
    "allies": {
        "window_days": 730, "top_n": 2, "min_shared_items": 2,
        "weights": {"shared_votes": 0.5, "shared_cosponsorships": 0.35, "shared_caucuses": 0.15},
        "alignment": {"weights": {"votes": 0.6, "cosponsorships": 0.3, "caucuses": 0.1}, "min_items": 2},
    },
}


def promise(status, snap="2024-10-01", progress=True):
    return {"status": status, "snapshotDate": snap, "progress": [{"status": status}] if progress else []}


def test_promise_adherence_average():
    m = scoring.promise_adherence([promise("kept"), promise("making_progress"), promise("broken")], CFG, TODAY)
    assert m["score"] == round(100 * (1 + 0.7 + 0) / 3, 1)
    assert m["inputs"]["byStatus"]["kept"] == 1 and m["enoughData"]


def test_promise_adherence_needs_minimum():
    m = scoring.promise_adherence([promise("kept"), promise("kept")], CFG, TODAY)
    assert m["score"] is None and not m["enoughData"]
    assert scoring.promise_adherence([], CFG, TODAY)["explanation"].startswith("No campaign promises")


def test_promise_adherence_ignores_promises_without_progress():
    ps = [promise("kept"), promise("kept"), promise("kept"), promise("broken", progress=False)]
    assert scoring.promise_adherence(ps, CFG, TODAY)["score"] == 100.0


def test_stale_no_visible_action_counts_less():
    fresh = [promise("no_visible_action", "2025-06-01")] * 3
    old = [promise("no_visible_action", "2022-10-01")] * 3
    assert scoring.promise_adherence(fresh, CFG, TODAY)["score"] == 30.0
    m = scoring.promise_adherence(old, CFG, TODAY)
    assert m["score"] == 15.0 and m["inputs"]["stale"] == 3


def test_alignment_is_neutral_and_weighted():
    m = scoring.alignment(3, 4, 1, 2, 0, 0, CFG)
    # votes 0.75 (w 0.6), bills 0.5 (w 0.3); caucuses unused -> weights rescaled to 2/3, 1/3
    assert m["score"] == round(100 * (0.75 * 0.6 / 0.9 + 0.5 * 0.3 / 0.9), 1)
    assert m["band"] is None
    assert scoring.alignment(1, 1, 0, 0, 0, 0, CFG)["score"] is None  # 1 item < min_items


def test_ally_score_minimum_shared():
    assert scoring.ally_score(1, 4, 0, 2, 0, 0, CFG) is None
    assert scoring.ally_score(2, 4, 1, 2, 0, 0, CFG) == round(100 * (0.5 * 0.5 / 0.85 + 0.5 * 0.35 / 0.85), 1)


def test_compute_end_to_end():
    people = [{"id": i, "party": p, "chamber": "house"} for i, p in [("A", "D"), ("B", "D"), ("C", "R")]]
    vote_files = {"house": {"members": [{"id": "A"}, {"id": "B"}, {"id": "C"}], "votes": [
        {"id": "h119-1-1", "date": "2026-05-01", "positions": "YYN"},
        {"id": "h119-1-2", "date": "2026-06-01", "positions": "YYN"},
        {"id": "h119-1-3", "date": "2020-06-01", "positions": "NNY"},   # outside the window
    ]}}
    bills = {"hr1-119": {"id": "hr1-119", "introduced": "2026-01-01", "sponsor": "A", "cosponsors": ["B"]},
             "hr2-119": {"id": "hr2-119", "introduced": "2026-01-01", "sponsor": "C", "cosponsors": []}}
    imap = {"issues": {"x": {
        "votes": [{"id": "h119-1-1", "proPosition": "Y"}, {"id": "h119-1-2", "proPosition": "Y"},
                  {"id": "h119-1-3", "proPosition": "Y"}],
        "bills": [{"id": "hr1-119", "stance": "pro"}, {"id": "hr2-119", "stance": "con"}],
        "caucuses": [{"id": "k", "stance": "pro"}]}}}
    caucuses = [{"id": "k", "name": "K Caucus", "members": ["A", "B"]}]
    per, summ = allies.compute(people, imap, [{"id": "x", "name": "X", "pro_means": "more x"}], vote_files, bills,
                               caucuses, CFG, TODAY)
    a = per["A"][0]
    assert a["alignment"]["score"] == 100.0
    assert [x["id"] for x in a["allies"]] == ["B"]          # C shares nothing with A
    assert a["allies"][0]["agree"] == 2 and a["allies"][0]["sharedCaucuses"] == ["k"]
    assert per["C"][0]["alignment"]["score"] == 0.0
    assert summ["issues"][0]["counted"] == {"votes": 2, "bills": 2, "caucuses": 1}
    assert summ["members"]["B"]["x"] == 100.0
