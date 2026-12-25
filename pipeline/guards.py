"""Stop suddenly missing or shrunken data from replacing good data.

Used by run_all.py around every fetcher:
    snap = Snapshot(NAME)      # before: count the records and copy the files it writes
    ... run the fetcher ...
    problems = snap.problems() # after: anything missing or suddenly smaller?
    snap.restore()             # put the old files back

Rules live in config/guards.yaml. A source with no entry there is not guarded.
"""
from __future__ import annotations

import filecmp
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

import common


def rules() -> dict[str, Any]:
    return common.load_config("guards.yaml")


def _match(root: Path, pattern: str) -> list[Path]:
    return sorted(p for p in root.glob(pattern) if p.is_file())


def count(root: Path, check: dict) -> tuple[int, frozenset]:
    """(records counted, which Congresses the files cover). An unreadable file counts as 0."""
    files = _match(root, check["files"])
    key = check.get("list")
    if not key:
        return len(files), frozenset()
    field = check.get("field")
    total, congresses = 0, set()
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        if data.get("congress") is not None:
            congresses.add(data["congress"])
        rows = data.get(key)
        if not isinstance(rows, (list, dict)):
            continue
        if field:
            rows = [r for r in (rows.values() if isinstance(rows, dict) else rows)
                    if isinstance(r, dict) and r.get(field) is not None]
        total += len(rows)
    return total, frozenset(congresses)


def compare(check: dict, before: tuple[int, frozenset], after: tuple[int, frozenset]) -> str | None:
    """One plain sentence when the new count breaks the rule, else None."""
    what = " with ".join(x for x in (check.get("list") or "files", check.get("field")) if x)
    name = f"{what} in {check['files']}"
    old, new = before[0], after[0]
    # A new Congress starts from zero, so its first counts are not compared with the last one's.
    if before[1] and after[1] - before[1]:
        return None
    if new < int(check.get("min", 0)):
        return f"{name}: {new:,} found, but at least {int(check['min']):,} expected (was {old:,})."
    if new < float(check.get("keep", 0)) * old:
        return f"{name}: fell from {old:,} to {new:,} in one run."
    return None


class Snapshot:
    def __init__(self, source: str, root: Path | None = None, spec: dict | None = None) -> None:
        self.root = root or common.DATA_DIR
        self.spec = spec if spec is not None else (rules().get("sources") or {}).get(source) or {}
        self.checks = self.spec.get("checks") or []
        self.before = [count(self.root, c) for c in self.checks]
        self._tmp = tempfile.TemporaryDirectory(prefix="guard-") if self.checks else None
        if self._tmp:
            for pattern in self.spec.get("owns") or []:
                for f in _match(self.root, pattern):
                    dest = Path(self._tmp.name) / f.relative_to(self.root)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dest)

    def problems(self) -> list[str]:
        out = [compare(c, b, count(self.root, c)) for c, b in zip(self.checks, self.before)]
        return [p for p in out if p]

    def restore(self) -> None:
        """Put back every file this source writes exactly as it was."""
        if not self._tmp:
            return
        saved = Path(self._tmp.name)
        for pattern in self.spec.get("owns") or []:
            for f in _match(self.root, pattern):
                if not (saved / f.relative_to(self.root)).exists():
                    f.unlink()
            for s in _match(saved, pattern):
                dest = self.root / s.relative_to(saved)
                if not dest.exists() or not filecmp.cmp(s, dest, shallow=False):
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(s, dest)

    def close(self) -> None:
        if self._tmp:
            self._tmp.cleanup()
            self._tmp = None
