"""Data-quality guards: bad data never replaces good data. Made-up files in a temp folder."""
import json
import types

import common
import guards
import pytest
import run_all

SPEC = {"owns": ["bills/*.json", "major.json"],
        "checks": [{"files": "bills/*.json", "list": "bills", "keep": 0.9, "min": 3}]}


def put(root, name, data):
    f = root / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data), encoding="utf-8")


def bills(n, congress=119):
    return {"congress": congress, "bills": [{"id": i} for i in range(n)]}


@pytest.fixture
def root(tmp_path):
    put(tmp_path, "bills/119.json", bills(100))
    put(tmp_path, "major.json", {"a": 1})
    put(tmp_path, "other.json", {"mine": False})
    return tmp_path


def snap(root, spec=SPEC):
    return guards.Snapshot("x", root=root, spec=spec)


def test_growth_and_small_dips_pass(root):
    s = snap(root)
    put(root, "bills/119.json", bills(91))
    assert s.problems() == []


def test_shrunk_data_is_caught_and_put_back(root):
    s = snap(root)
    put(root, "bills/119.json", bills(40))
    put(root, "bills/new.json", {"bills": []})
    put(root, "other.json", {"mine": True})
    assert "fell from 100 to 40" in s.problems()[0]
    s.restore()
    assert len(json.loads((root / "bills/119.json").read_text())["bills"]) == 100
    assert not (root / "bills/new.json").exists()          # written by the bad run
    assert json.loads((root / "other.json").read_text())["mine"] is True  # another source's file


@pytest.mark.parametrize("break_it", [
    lambda f: f.unlink(),
    lambda f: f.write_text("{not json"),
    lambda f: f.write_text("[]"),
])
def test_missing_or_unreadable_file_is_caught(root, break_it):
    s = snap(root)
    break_it(root / "bills/119.json")
    assert s.problems()
    s.restore()
    assert len(json.loads((root / "bills/119.json").read_text())["bills"]) == 100


def test_new_congress_may_start_small(root):
    s = snap(root)
    put(root, "bills/120.json", bills(0, congress=120))
    assert s.problems() == []


def test_old_congress_must_stay_whole_when_a_new_one_begins(root):
    s = snap(root)
    (root / "bills/119.json").unlink()
    put(root, "bills/120.json", bills(500, congress=120))
    assert "119th" in s.problems()[0] or "fell from 100 to 0" in s.problems()[0]


def test_single_file_that_moves_to_a_new_congress_is_held_only_to_min(tmp_path):
    check = {"files": "major_bills.json", "list": "bills", "keep": 0.7}
    assert guards.compare(check, {119: 600}, {120: 0}) is None
    assert "fell from 600 to 10" in guards.compare(check, {119: 600}, {119: 10})
    assert guards.compare({**check, "min": 5}, {119: 600}, {120: 0})


def test_field_counts_only_filled_rows(tmp_path):
    put(tmp_path, "m.json", {"members": {"a": {"s": 1}, "b": {"s": None}, "c": {}}})
    assert guards.count(tmp_path, {"files": "m.json", "list": "members", "field": "s"}) == {None: 1}


def _fetcher(fn):
    return types.SimpleNamespace(NAME="fake", run=fn)


@pytest.fixture
def guarded(root, monkeypatch):
    monkeypatch.setattr(common, "DATA_DIR", root)
    monkeypatch.setattr(guards, "rules", lambda: {"sources": {"fake": {**SPEC, "min_items": 5}}})
    return root


def test_run_one_ok(guarded):
    entry = {"lastSuccess": "old"}
    assert run_all.run_one(_fetcher(lambda: {"items": 9, "warnings": ["w"]}), entry)
    assert entry["status"] == "ok" and entry["held"] is False and entry["lastSuccess"] != "old" and entry["items"] == 9


def test_run_one_holds_shrunken_data_unless_accepted(guarded):
    def shrink():
        put(guarded, "bills/119.json", bills(10))
        return {"items": 10}
    entry = {"lastSuccess": "old"}
    assert not run_all.run_one(_fetcher(shrink), entry)
    assert entry["held"] is True and entry["status"] == "error" and entry["lastSuccess"] == "old"
    assert len(json.loads((guarded / "bills/119.json").read_text())["bills"]) == 100
    assert run_all.run_one(_fetcher(shrink), entry, accept_shrink=True)
    assert len(json.loads((guarded / "bills/119.json").read_text())["bills"]) == 10


def test_run_one_crash_halfway_is_put_back(guarded):
    def crash():
        put(guarded, "bills/119.json", bills(1))
        raise RuntimeError("boom")
    entry = {}
    assert not run_all.run_one(_fetcher(crash), entry)
    assert entry["held"] is True and "boom" in entry["error"]
    assert len(json.loads((guarded / "bills/119.json").read_text())["bills"]) == 100


def test_run_one_too_few_items_is_an_error(guarded):
    entry = {}
    assert not run_all.run_one(_fetcher(lambda: {"items": 0}), entry)
    assert entry["status"] == "error" and entry["held"] is False


def test_every_fetcher_has_a_guard_and_a_plain_name():
    from fetchers import load_all
    src = guards.rules()["sources"]
    for f in load_all():
        assert {"label", "what", "schedule", "max_age_hours", "owns", "checks"} <= set(src[f.NAME]), f.NAME
    assert set(src) == {f.NAME for f in load_all()}


def test_http_get_caches_requests_with_repeated_parameters(tmp_path, monkeypatch):
    """This crashed every Federal Register request from Dec 18 to Dec 25, 2026."""
    calls = []

    class Res:
        status_code, text, content, headers, encoding = 200, '{"ok": 1}', b'{"ok": 1}', {}, "utf-8"

        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": 1}

    def get(*a, **k):
        calls.append(k)
        return Res()

    monkeypatch.setattr(common, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(common.requests, "get", get)
    monkeypatch.setattr(common.requests.Session, "get", get)
    p = [("fields[]", "title"), ("fields[]", "date"), ("api_key", "zzz")]
    common.http_get("https://example.test/a", params=p, min_interval=0, cache_hours=1)
    common.http_get("https://example.test/a", params=p, min_interval=0, cache_hours=1)
    assert len(calls) == 1  # the second answer came from the cache
