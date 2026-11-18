"""In-memory shortage store: the single source of every figure the app shows.

Tools and REST routes only call this module. It loads the two most recent BDPM
snapshots from disk on first access; `reset` drops them so the next access
reloads from disk.
"""

from __future__ import annotations

import os
import threading
from datetime import date
from pathlib import Path

from alternatives import find_alternatives
from cases import load_cases
from priority import priority
from signals import Signal, diff, signals_for_cis, signals_since, sort_signals
from snapshot import Snapshot, latest_snapshot_dirs, load_snapshot

DEFAULT_SNAPSHOT_ROOT = Path(__file__).resolve().parents[1] / "data" / "snapshots"
DEFAULT_CASES_FILE = Path(__file__).resolve().parents[1] / "data" / "cases.json"


_PRIORITY_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


class NoSnapshotError(RuntimeError):
    """No dated snapshot directory exists under the snapshot root."""


class ShortageStore:
    """Process-wide state of the demo. A lock guards every load, read and `reset`."""

    def __init__(self, snapshot_root: Path, cases_file: Path | None = None) -> None:
        self._root = Path(snapshot_root)
        self._cases_file = Path(cases_file or os.environ.get("CASES_FILE") or DEFAULT_CASES_FILE)
        self._lock = threading.Lock()
        self._loaded: tuple[Snapshot, Snapshot | None] | None = None

    def _load(self) -> tuple[Snapshot, Snapshot | None]:
        # Caller holds the lock.
        if self._loaded is None:
            dirs = latest_snapshot_dirs(self._root)
            if not dirs:
                raise NoSnapshotError(
                    "No BDPM snapshot found: collect one with `uv run python scripts/collect_snapshot.py` from agent/."
                )
            active = load_snapshot(dirs[0])
            previous = load_snapshot(dirs[1]) if len(dirs) > 1 else None
            self._loaded = (active, previous)
        return self._loaded

    def _demo_cis(self) -> set[str]:
        # A missing cases file pins nothing; an invalid one raises.
        if not self._cases_file.is_file():
            return set()
        return {c.cis for c in load_cases(self._cases_file)}

    def reset(self) -> None:
        """Drop the loaded snapshots; the next access reads them from disk again."""
        with self._lock:
            self._loaded = None

    @property
    def snapshot(self) -> Snapshot:
        """The active (most recent) snapshot."""
        with self._lock:
            return self._load()[0]

    def signals(self, since: date) -> list[dict]:
        """Prioritised signals of the active snapshot since `since`: HIGH first, then newest first.

        The latest lines of the demo-case CIS are always listed, first, whatever
        `since` is. Each (CIS, CIP13) appears once. Status changes and removals against the
        previous snapshot are observed on the active snapshot's date, so they are
        listed only when that date is not before `since`.
        """
        with self._lock:
            active, previous = self._load()
            demo = self._demo_cis()
        found = signals_since(active, since)
        if previous is not None and active.date >= since:
            # One entry per presentation: the window entry wins over the diff entry.
            listed = {(s.cis, s.cip13) for s in found}
            found = sort_signals(found + [s for s in diff(previous, active) if (s.cis, s.cip13) not in listed])
        listed = {(s.cis, s.cip13) for s in found}
        found = sort_signals(found + [s for s in signals_for_cis(active, demo) if (s.cis, s.cip13) not in listed])
        serialized = [_serialize(active, s, s.cis in demo) for s in found]
        # Stable sort: within one group and priority the date-then-CIS order of `sort_signals` is kept.
        serialized.sort(key=lambda s: (not s["demoCase"], _PRIORITY_RANK[s["priority"]]))
        return serialized


def _serialize(snapshot: Snapshot, signal: Signal, demo_case: bool) -> dict:
    specialty = snapshot.specialties.get(signal.cis)
    is_mitm = signal.cis in snapshot.mitm
    if signal.kind == "removed":
        alternatives, level = 0, "LOW"
    else:
        alternatives = sum(1 for a in find_alternatives(snapshot, signal.cis) if a.availability == "available")
        level = priority(signal.status, is_mitm, alternatives)
    return {
        "cis": signal.cis,
        "cip13": signal.cip13,
        "name": specialty.name if specialty else None,
        "holder": specialty.holder if specialty else None,
        "kind": signal.kind,
        "status": signal.status,
        "label": signal.label,
        "updated": signal.updated.isoformat(),
        "ansmUrl": signal.ansm_url,
        "isMitm": is_mitm,
        "alternatives": alternatives,
        "priority": level,
        "synthetic": signal.synthetic,
        "demoCase": demo_case,
    }


# One store per process, not per request: tools run outside requests and in threads.
_store = ShortageStore(Path(os.environ.get("SNAPSHOT_ROOT") or DEFAULT_SNAPSHOT_ROOT))


def get_store() -> ShortageStore:
    """The process-wide store."""
    return _store
