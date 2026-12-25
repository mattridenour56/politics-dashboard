"""News summaries backed by articles, holding files back from the site, fairness counts, home lists."""
import json
import types
from datetime import date

import pytest
import scoring
import validate_ai as va
from fetchers import executive, fairness, home

REFS = types.SimpleNamespace(people={"X1": {"id": "X1", "chamber": "house"}}, min_articles=2,
                             not_articles=("news.google.com", "google.com"))
A, B = "https://www.example.com/a", "https://news.test/b"
GOOGLE = "https://news.google.com/rss/articles/abc"


def news(read, *urls, pid="X1"):
    return {"id": pid, "storiesRead": read, "sources": [{"url": u, "title": "t"} for u in urls]}


def errors(doc, refs=REFS):
    rep = va.Report()
    va.check_news(f"news/{doc['id']}.json", doc, refs, rep)
    return rep.errors


def test_summary_from_two_read_articles_passes():
    assert errors(news(2, A, B)) == []
    assert errors(news(4, A, B)) == []


@pytest.mark.parametrize("doc", [
    news(0, A, B),              # honest zero: allowed by the schema, still kept off the site
    news(1, A),                 # one article is not enough
    news(5),                    # a number with nothing behind it
    news(5, A),                 # a raised number does not help
    news(2, GOOGLE, A),         # a Google News link is not an article
    news(2, A, A + "/"),        # the same page twice
    news(2, A, "https://m.example.com/a?utm_source=x"),
    news(2, A, B, "https://c.test/c"),  # more sources than articles read
])
def test_unbacked_summary_fails(doc):
    assert errors(doc)


def test_message_never_suggests_raising_the_number():
    msg = " ".join(errors(news(1, A)))
    assert "Remove this file" in msg and "true number" in msg


def test_schema_allows_an_honest_zero():
    schema = json.loads((va.SCHEMA_DIR / "news.schema.json").read_text())
    assert schema["properties"]["storiesRead"]["minimum"] == 0


def test_left_office_is_a_warning_only_for_files_that_already_existed(monkeypatch):
    rep = va.Report()
    monkeypatch.setattr(va, "at_base", lambda base, path: {"id": "GONE"})
    va.check_person("promises/GONE.json", "GONE", False, "in office", rep)
    assert not rep.errors and len(rep.warnings) == 1
    monkeypatch.setattr(va, "at_base", lambda base, path: None)
    va.check_person("promises/GONE.json", "GONE", False, "in office", rep)
    assert len(rep.errors) == 1


def test_hold_back_removes_only_failing_files_from_the_built_site(tmp_path):
    (tmp_path / "ai/news").mkdir(parents=True)
    for n in ("good", "bad"):
        (tmp_path / f"ai/news/{n}.json").write_text("{}")
    rep = va.Report()
    rep.err("news/bad.json", "not enough articles")
    va.hold_back(tmp_path, rep)
    assert (tmp_path / "ai/news/good.json").exists() and not (tmp_path / "ai/news/bad.json").exists()
    held = json.loads((tmp_path / "held.json").read_text())["held"]
    assert held == [{"file": "ai/news/bad.json", "reasons": ["not enough articles"]}]


def test_hold_back_refuses_the_repo_data():
    with pytest.raises(SystemExit):
        va.hold_back(va.DATA_DIR, va.Report())


# ---------------------------------------------------------------- fairness

def test_groups_count_each_member_once_per_scope():
    m = [{"id": "a", "party": "D", "chamber": "house"}, {"id": "b", "party": "R", "chamber": "senate"},
         {"id": "c", "party": None, "chamber": "house"}]
    g = {x["id"]: x["ids"] for x in fairness.build_groups(m)}
    assert g == {"all-D": ["a"], "all-R": ["b"], "all-none": ["c"], "house-D": ["a"], "house-none": ["c"], "senate-R": ["b"]}


def test_spread():
    assert fairness.spread([])["median"] is None
    assert fairness.spread([10, 20, 30, 40, 50]) == {"median": 30, "average": 30, "low": 20, "high": 40}


def test_judgment_call_shows_both_scores_and_keeps_the_real_one():
    cfg = scoring.load_scoring_config()
    row = lambda i, s: {"id": f"X1-p{i}", "status": s, "text": "t", "source": "u", "added": "2026-12-01",  # noqa: E731
                        "progress": [{"date": "2026-12-01", "status": s}]}
    f = {"promises": [row(1, "moved_against"), row(2, "kept"), row(3, "kept")]}
    call = {"person": "X1", "promises": ["X1-p1"], "call": "c", "why": "w", "other": "o"}
    today = date(2026, 12, 25)
    real = scoring.promise_adherence(f["promises"], cfg, today)["score"]
    changed = fairness.call_row({**call, "alternative": "kept"}, None, f, cfg, today)
    assert changed["score"] == real and changed["scoreOther"] > real
    left_out = fairness.call_row({**call, "alternative": "leave_out"}, None, f, cfg, today)
    assert left_out["scoreOther"] is None  # only two promises left: not enough data
    assert f["promises"][0]["status"] == "moved_against"  # the record itself is untouched


# ---------------------------------------------------------------- home and executive

def test_missed_votes():
    f = {"members": [{"id": "a"}, {"id": "b"}, {"id": "c"}],
         "votes": [{"date": "2026-11-30", "positions": "VVV"}, {"date": "2026-12-01", "positions": "YV."},
                   {"date": "2026-12-02", "positions": "VVY"}]}
    assert home.missed_votes([f], "2026-12-01", 10) == [{"id": "b", "missed": 2, "held": 2}, {"id": "a", "missed": 1, "held": 2}]
    assert len(home.missed_votes([f], "2026-12-01", 1)) == 1


def test_executive_reports_an_error_when_every_request_fails(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(executive, "fr_search", boom)
    monkeypatch.setattr(executive, "write_json", lambda *a, **k: None)
    with pytest.raises(RuntimeError, match="Every Federal Register request failed"):
        executive.run()
