"""Tests for small helpers in the money fetcher (no network)."""
from datetime import datetime

from fetchers import money


def test_current_cycle():
    assert money.current_cycle(datetime(2026, 12, 15)) == 2026
    assert money.current_cycle(datetime(2027, 1, 5)) == 2028


def test_summary_uses_newest_cycle_with_totals():
    m = {"byCycle": {
        "2026": {"totals": None},
        "2024": {"totals": {"receipts": 1000.0, "contributions": 800.0, "individualUnitemized": 400.0, "pac": 80.0,
                            "cashOnHand": 5.0, "coverageEnd": "2024-12-31"},
                 "byState": {"homePct": 61.5}},
    }}
    s = money.summarize(m, [2026, 2024])
    assert s["cycle"] == 2024 and s["smallDollarPct"] == 50.0 and s["pacPct"] == 10.0 and s["homeStatePct"] == 61.5


def test_summary_none_without_totals():
    assert money.summarize({"byCycle": {}}, [2026, 2024]) is None


def test_committee_labels():
    assert money._committee_label({"committee_type": "Y", "designation": "U"}) == "party committee"
    assert money._committee_label({"committee_type": "N", "designation": "J"}) == "joint fundraising committee"
    assert money._committee_label({"committee_type": "Q", "designation": "D"}) == "leadership PAC"
    assert money._committee_label({"committee_type": "O", "designation": "U"}) == "super PAC"
    assert money._committee_label({"committee_type": "Q", "designation": "B"}) == "lobbyist/registrant PAC"
    assert money._committee_label({"committee_type": "Q", "designation": "U"}) == "PAC"
