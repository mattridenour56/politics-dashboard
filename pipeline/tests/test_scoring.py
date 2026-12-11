"""Unit tests for pipeline/scoring.py, using small made-up inputs (no network, no data files)."""
from datetime import date, timedelta

import pytest

import scoring

TODAY = date(2026, 12, 11)


def cfg(**over):
    """A scoring config like config/scoring.yaml, with small minimums so tiny inputs score."""
    base = {
        "bands": {"good": 70, "fair": 40},
        "attendance": {"window_days": 365, "min_votes_held": 4, "count_present_as_voting": True},
        "party_line": {"window_days": 365, "min_votes": 2, "only_partisan_votes": True,
                       "independents_use_caucus_party": True, "skip_if_yes_share_above": 0.9},
        "effectiveness": {"min_bills_sponsored": 2, "bill_types": ["HR", "S"],
                          "stage_points": {"introduced": 0, "committee_action": 1, "reported": 2,
                                           "passed_one_chamber": 4, "passed_both": 6, "became_law": 8},
                          "commemorative_weight": 0.25, "commemorative_title_keywords": ["post office"],
                          "full_score_points_per_bill": 2.0},
        "bipartisanship": {"min_bills": 2, "weights": {"others_cosponsor_my_bills": 0.5, "i_cosponsor_their_bills": 0.5},
                           "target_share": 0.5},
    }
    for k, v in over.items():
        base[k] = {**base[k], **v}
    return base


def days_ago(n):
    return (TODAY - timedelta(days=n)).isoformat()


# ------------------------------------------------------------------ helpers

def test_band_edges():
    c = cfg()
    assert scoring.band(70, c) == "good"
    assert scoring.band(69.9, c) == "fair"
    assert scoring.band(40, c) == "fair"
    assert scoring.band(39.9, c) == "poor"
    assert scoring.band(None, c) is None


def test_weights_are_rescaled():
    assert scoring.normalized({"a": 2, "b": 2}) == {"a": 0.5, "b": 0.5}
    assert scoring.normalized({"a": 0, "b": 0}) == {"a": 0.0, "b": 0.0}


def test_party_positions():
    pos = scoring.party_positions([("D", "Y"), ("D", "Y"), ("D", "N"), ("R", "N"), ("R", "N"), ("R", "V")])
    assert pos["D"] == "Y" and pos["R"] == "N"
    assert pos["yesShare"] == pytest.approx(2 / 5)
    tie = scoring.party_positions([("D", "Y"), ("D", "N")])
    assert tie["D"] is None and tie["R"] is None


# ------------------------------------------------------------------ attendance

def test_attendance_basic():
    rows = [{"date": days_ago(i), "code": c} for i, c in enumerate("YNPVYV")]
    m = scoring.attendance(rows, cfg(), TODAY)
    assert m["inputs"]["votesHeld"] == 6
    assert m["inputs"]["votesCast"] == 4          # Y, N, P, Y (present counts)
    assert m["score"] == pytest.approx(66.7)
    assert m["band"] == "fair"
    assert "4 of 6" in m["explanation"]


def test_attendance_present_not_counted_when_switched_off():
    rows = [{"date": days_ago(i), "code": c} for i, c in enumerate("YPPY")]
    m = scoring.attendance(rows, cfg(attendance={"count_present_as_voting": False}), TODAY)
    assert m["score"] == 50.0


def test_attendance_window_drops_old_votes():
    rows = [{"date": days_ago(400), "code": "V"}] * 10 + [{"date": days_ago(1), "code": "Y"}] * 4
    assert scoring.attendance(rows, cfg(), TODAY)["score"] == 100.0


def test_attendance_not_enough_data():
    m = scoring.attendance([{"date": days_ago(1), "code": "Y"}], cfg(), TODAY)
    assert m["score"] is None and m["enoughData"] is False and m["band"] is None


def test_attendance_not_applicable():
    m = scoring.attendance([], cfg(), TODAY, not_applicable="Speaker")
    assert m["score"] is None and m["explanation"] == "Speaker"


def test_changing_config_changes_score():
    rows = [{"date": days_ago(1), "code": "P"}] * 2 + [{"date": days_ago(1), "code": "Y"}] * 2
    on = scoring.attendance(rows, cfg(), TODAY)["score"]
    off = scoring.attendance(rows, cfg(attendance={"count_present_as_voting": False}), TODAY)["score"]
    assert on != off


# ------------------------------------------------------------------ party line

PARTISAN = {"D": "Y", "R": "N", "yesShare": 0.5}
BIPARTISAN = {"D": "Y", "R": "Y", "yesShare": 0.8}
LOPSIDED = {"D": "Y", "R": "N", "yesShare": 0.95}


def pl(code, positions, party="D"):
    return {"date": days_ago(1), "code": code, "party": party, "positions": positions}


def test_party_line_counts_only_partisan_votes():
    rows = [pl("Y", PARTISAN), pl("N", PARTISAN), pl("Y", PARTISAN), pl("N", BIPARTISAN), pl("V", PARTISAN)]
    m = scoring.party_line(rows, cfg(), TODAY, party_label="Democrats")
    assert m["inputs"]["votesCounted"] == 3
    assert m["inputs"]["votesWithParty"] == 2
    assert m["inputs"]["skippedNotPartisan"] == 1
    assert m["score"] == pytest.approx(66.7)
    assert "Democrats" in m["explanation"]


def test_party_line_skips_lopsided_votes():
    rows = [pl("Y", PARTISAN), pl("Y", PARTISAN), pl("N", LOPSIDED)]
    m = scoring.party_line(rows, cfg(), TODAY)
    assert m["inputs"]["skippedLopsided"] == 1 and m["score"] == 100.0


def test_party_line_all_votes_when_partisan_filter_off():
    rows = [pl("Y", PARTISAN), pl("N", BIPARTISAN)]
    m = scoring.party_line(rows, cfg(party_line={"only_partisan_votes": False}), TODAY)
    assert m["inputs"]["votesCounted"] == 2 and m["score"] == 50.0


def test_party_line_republican():
    rows = [pl("N", PARTISAN, "R"), pl("N", PARTISAN, "R"), pl("Y", PARTISAN, "R")]
    assert scoring.party_line(rows, cfg(), TODAY)["score"] == pytest.approx(66.7)


def test_party_line_not_enough():
    assert scoring.party_line([pl("Y", PARTISAN)], cfg(), TODAY)["score"] is None


# ------------------------------------------------------------------ effectiveness

def test_effectiveness():
    bills = [
        {"type": "HR", "stage": "became_law", "title": "Big Act"},      # 8 points
        {"type": "HR", "stage": "introduced", "title": "Small Act"},    # 0
        {"type": "S", "stage": "reported", "title": "Other Act"},       # 2
        {"type": "HRES", "stage": "passed_one_chamber", "title": "x"},  # not counted (type)
    ]
    m = scoring.effectiveness(bills, cfg())
    assert m["inputs"]["billsIntroduced"] == 3
    assert m["inputs"]["advancedPastCommittee"] == 2
    # average 10/3 = 3.33 points per bill vs 2.0 full -> capped at 100
    assert m["score"] == 100.0


def test_effectiveness_commemorative_counts_less():
    bills = [{"type": "HR", "stage": "reported", "title": "A"},
             {"type": "HR", "stage": "became_law", "title": "To name the Post Office in Town"}]
    m = scoring.effectiveness(bills, cfg())
    # (1*2 + 0.25*8) / 1.25 = 3.2 points per bill -> 160% -> capped
    assert m["inputs"]["commemorative"] == 1
    bills2 = [{"type": "HR", "stage": "introduced", "title": "A"},
              {"type": "HR", "stage": "committee_action", "title": "B"}]
    assert scoring.effectiveness(bills2, cfg())["score"] == 25.0   # 0.5 avg / 2.0


def test_effectiveness_not_enough():
    assert scoring.effectiveness([{"type": "HR", "stage": "introduced"}], cfg())["enoughData"] is False


# ------------------------------------------------------------------ bipartisanship

def test_bipartisanship_both_parts():
    m = scoring.bipartisanship({"same": 6, "other": 4}, {"same": 9, "other": 1}, 3, cfg())
    # a = 0.4/0.5 = 0.8, b = 0.1/0.5 = 0.2 -> 50
    assert m["score"] == 50.0
    assert m["inputs"]["shares"] == {"others_cosponsor_my_bills": 0.4, "i_cosponsor_their_bills": 0.1}


def test_bipartisanship_caps_each_part():
    m = scoring.bipartisanship({"same": 0, "other": 10}, {"same": 0, "other": 10}, 5, cfg())
    assert m["score"] == 100.0


def test_bipartisanship_one_part_only():
    # Only 1 bill of their own -> part a dropped, part b gets full weight.
    m = scoring.bipartisanship({"same": 1, "other": 1}, {"same": 3, "other": 1}, 1, cfg())
    assert m["inputs"]["weightsUsed"] == {"i_cosponsor_their_bills": 1.0}
    assert m["score"] == 50.0


def test_bipartisanship_weights_matter():
    a, b = {"same": 5, "other": 5}, {"same": 10, "other": 0}
    even = scoring.bipartisanship(a, b, 5, cfg())["score"]
    tilted = scoring.bipartisanship(a, b, 5, cfg(bipartisanship={"weights": {"others_cosponsor_my_bills": 0.9,
                                                                             "i_cosponsor_their_bills": 0.1}}))["score"]
    assert even == 50.0 and tilted == 90.0


def test_bipartisanship_not_enough():
    assert scoring.bipartisanship({}, {}, 0, cfg())["score"] is None


def test_real_config_loads_and_has_knobs():
    c = scoring.load_scoring_config()
    for key in ("attendance", "party_line", "effectiveness", "bipartisanship", "bands"):
        assert key in c
