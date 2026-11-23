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

from alternatives import find_alternatives, substance_group
from cases import load_cases
from priority import priority
from signals import Signal, diff, signals_for_cis, signals_since, sort_signals, with_previous_status
from snapshot import Snapshot, latest_snapshot_dirs, load_snapshot

DEFAULT_SNAPSHOT_ROOT = Path(__file__).resolve().parents[1] / "data" / "snapshots"
DEFAULT_CASES_FILE = Path(__file__).resolve().parents[1] / "data" / "cases.json"


# Approved notes kept in memory: the oldest is dropped beyond this.
MAX_STORED_NOTES = 100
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
        self._notes: list[dict] = []
        # Effects already applied, by `<thread id>:<tool call id>`: a resumed run replays its tool.
        self._applied: dict[str, list[str]] = {}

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
        """Drop the loaded snapshots and every applied effect; the next access reads from disk again."""
        with self._lock:
            self._loaded = None
            self._notes = []
            self._applied = {}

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
        if previous is not None:
            found = with_previous_status(found, previous)
        serialized = [_serialize(active, s, s.cis in demo) for s in found]
        # Stable sort: within one group and priority the date-then-CIS order of `sort_signals` is kept.
        serialized.sort(key=lambda s: (not s["demoCase"], _PRIORITY_RANK[s["priority"]]))
        return serialized

    def shortage(self, cis: str) -> dict | None:
        """The state of one CIS: its latest dispo lines and the priority the signals list shows.

        None when the active snapshot has no line for the CIS.
        """
        with self._lock:
            active = self._load()[0]
            demo = self._demo_cis()
        lines = signals_for_cis(active, {cis})
        if not lines:
            return None
        rows = [_serialize(active, s, s.cis in demo) for s in lines]
        top = min(rows, key=lambda r: _PRIORITY_RANK[r["priority"]])
        return {
            "cis": cis,
            "name": top["name"],
            "holder": top["holder"],
            "isMitm": top["isMitm"],
            "priority": top["priority"],
            "dispo": [
                {"cip13": r["cip13"], "status": r["status"], "label": r["label"], "updated": r["updated"]}
                for r in rows
            ],
            "ansmUrl": top["ansmUrl"],
        }

    def alternatives(self, cis: str) -> list[dict]:
        """Same-substance alternatives of one CIS, as `find_alternatives` returns them."""
        with self._lock:
            active = self._load()[0]
        return [
            {
                "cis": a.cis,
                "name": a.name,
                "holder": a.holder,
                "kind": a.kind,
                "availability": a.availability,
                "genericGroup": a.generic_group,
            }
            for a in find_alternatives(active, cis)
        ]

    def apply_effects(self, key: str, cis: str, effect_ids: list[str], plan: dict) -> list[str]:
        """Apply the approved effects once per `key`; a repeated key returns the first result.

        `plan` carries what each effect needs (`note`, `alternativeCis`). Returns the ids applied.
        """
        with self._lock:
            if key in self._applied:
                return list(self._applied[key])
            applied = []
            for effect_id in effect_ids:
                if effect_id == "prescriber_note":
                    self._notes.append(
                        {"cis": cis, "note": plan["note"], "alternativeCis": list(plan.get("alternativeCis", []))}
                    )
                    applied.append(effect_id)
            del self._notes[: -MAX_STORED_NOTES]
            self._applied[key] = applied
            return list(applied)

    def notes(self) -> list[dict]:
        """The prescriber notes stored by approved plans."""
        with self._lock:
            return [dict(n) for n in self._notes]


def _serialize(snapshot: Snapshot, signal: Signal, demo_case: bool) -> dict:
    specialty = snapshot.specialties.get(signal.cis)
    is_mitm = signal.cis in snapshot.mitm
    if signal.kind == "removed":
        alternatives, level = 0, "LOW"
    else:
        alternatives = sum(1 for a in find_alternatives(snapshot, signal.cis) if a.availability == "available")
        level = priority(signal.status, is_mitm, alternatives)
    key, group_label = substance_group(snapshot, signal.cis)
    row = {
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
        "substance": {"key": key, "label": group_label},
    }
    if signal.previous_status is not None:
        row["previousStatus"] = signal.previous_status
    return row


# One store per process, not per request: tools run outside requests and in threads.
_store = ShortageStore(Path(os.environ.get("SNAPSHOT_ROOT") or DEFAULT_SNAPSHOT_ROOT))


def get_store() -> ShortageStore:
    """The process-wide store."""
    return _store
