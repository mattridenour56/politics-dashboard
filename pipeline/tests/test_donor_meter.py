"""Tests for the donor-sources meter (scoring.donor_sources), with made-up money."""
import pytest

import scoring


def cfg(**over):
    base = {
        "bands": {"good": 70, "fair": 40},
        "donor_sources": {
            "cycles": 1, "fallback_to_previous_cycle": True, "share_base": "contributions", "min_receipts": 10000,
            "rewards": {"small_dollar_share": 0.4, "home_state_share": 0.2},
            "penalties": {"pac_share": 0.3, "out_of_state_share": 0.1},
            "caps": {}, "floor": -0.3, "ceiling": 0.4,
        },
    }
    base["donor_sources"].update(over)
    return base


def cyc(cycle=2026, contributions=100_000, unitemized=50_000, itemized=30_000, pac=20_000, home=0.5, receipts=None):
    return {"cycle": cycle, "receipts": receipts if receipts is not None else contributions, "contributions": contributions,
            "individualUnitemized": unitemized, "individualItemized": itemized, "pac": pac, "homeStateItemizedShare": home}


def test_shares_are_fractions_of_contributions():
    s = scoring.donor_shares(cyc())
    assert s["small_dollar_share"] == pytest.approx(0.5)
    assert s["pac_share"] == pytest.approx(0.2)
    assert s["home_state_share"] == pytest.approx(0.15)      # 30% itemized * half from home
    assert s["out_of_state_share"] == pytest.approx(0.15)


def test_score_formula():
    # raw = .4*.5 + .2*.15 - .3*.2 - .1*.15 = .2 + .03 - .06 - .015 = .155 ; (.155+.3)/.7 = 65
    m = scoring.donor_sources([cyc()], cfg())
    assert m["score"] == pytest.approx(65.0)
    assert m["band"] == "fair"
    assert "50% small gifts" in m["explanation"]
    assert m["inputs"]["cycle"] == 2026


def test_all_small_dollar_scores_high_all_pac_scores_zero():
    best = scoring.donor_sources([cyc(unitemized=100_000, itemized=0, pac=0, home=1.0)], cfg())
    worst = scoring.donor_sources([cyc(unitemized=0, itemized=0, pac=100_000, home=0.0)], cfg())
    assert best["score"] == 100.0          # raw .4 -> ceiling
    assert worst["score"] == 0.0           # raw -.3 -> floor


def test_not_enough_money():
    m = scoring.donor_sources([cyc(contributions=5_000, unitemized=5_000, itemized=0, pac=0)], cfg())
    assert m["score"] is None and not m["enoughData"]


def test_falls_back_to_previous_cycle_early_in_new_cycle():
    new = cyc(cycle=2028, contributions=2_000, unitemized=2_000, itemized=0, pac=0)
    old = cyc(cycle=2026)
    m = scoring.donor_sources([new, old], cfg())
    assert m["score"] == pytest.approx(65.0)
    assert m["inputs"]["cycle"] == 2026 and "note" in m["inputs"]
    off = scoring.donor_sources([new, old], cfg(fallback_to_previous_cycle=False))
    assert off["score"] is None


def test_missing_home_state_split_is_not_faked():
    m = scoring.donor_sources([cyc(home=None)], cfg())
    assert m["score"] is None
    assert "home_state_share" in m["inputs"]["missing"]


def test_weights_are_editable_and_caps_apply():
    no_pac_penalty = scoring.donor_sources([cyc()], cfg(penalties={"pac_share": 0.0, "out_of_state_share": 0.1}))
    assert no_pac_penalty["score"] > 65.0
    capped = scoring.donor_sources([cyc(unitemized=90_000, itemized=0, pac=10_000)], cfg(caps={"small_dollar_share": 0.5}))
    uncapped = scoring.donor_sources([cyc(unitemized=90_000, itemized=0, pac=10_000)], cfg())
    assert capped["score"] < uncapped["score"]


def test_two_cycles_combined():
    a = cyc(cycle=2026, contributions=100_000, unitemized=100_000, itemized=0, pac=0, home=0.0)
    b = cyc(cycle=2024, contributions=100_000, unitemized=0, itemized=0, pac=100_000, home=0.0)
    m = scoring.donor_sources([a, b], cfg(cycles=2))
    assert m["inputs"]["cycle"] == "2026+2024"
    assert m["inputs"]["shares"]["small_dollar_share"] == pytest.approx(0.5)


def test_receipts_base():
    m = scoring.donor_sources([cyc(receipts=200_000)], cfg(share_base="receipts"))
    assert m["inputs"]["shares"]["small_dollar_share"] == pytest.approx(0.25)


def test_no_data():
    assert scoring.donor_sources([], cfg())["score"] is None


def test_real_config_has_donor_section():
    real = scoring.load_scoring_config()
    d = real["donor_sources"]
    for k in ("rewards", "penalties", "floor", "ceiling", "min_receipts", "share_base", "caps"):
        assert k in d
