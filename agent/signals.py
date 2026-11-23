"""Shortage signals derived from the availability rows of a snapshot."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from typing import Literal

from bdpm import DispoRow
from snapshot import Snapshot

SignalKind = Literal["new_shortage", "new_tension", "discontinued", "back_in_stock", "status_change", "removed"]

_KIND_BY_STATUS: dict[int, SignalKind] = {
    1: "new_shortage",
    2: "new_tension",
    3: "discontinued",
    4: "back_in_stock",
}


@dataclass(frozen=True)
class Signal:
    cis: str
    cip13: str | None
    kind: SignalKind
    status: int
    label: str
    updated: date
    ansm_url: str
    synthetic: bool
    previous_status: int | None = None


def latest_dispo(rows: list[DispoRow]) -> dict[tuple[str, str | None], DispoRow]:
    """Keep one line per (CIS, CIP13): the latest `updated`; on a tie, the later row in file order."""
    latest: dict[tuple[str, str | None], DispoRow] = {}
    for row in rows:
        key = (row.cis, row.cip13)
        kept = latest.get(key)
        if kept is None or row.updated >= kept.updated:
            latest[key] = row
    return latest


def _signal(row: DispoRow, kind: SignalKind) -> Signal:
    return Signal(
        cis=row.cis,
        cip13=row.cip13,
        kind=kind,
        status=row.status,
        label=row.label,
        updated=row.updated,
        ansm_url=row.ansm_url,
        synthetic=row.synthetic,
    )


def sort_signals(signals: list[Signal]) -> list[Signal]:
    # Newest first, then CIS, then CIP13 with None first.
    signals.sort(key=lambda s: (s.cis, s.cip13 is not None, s.cip13 or ""))
    signals.sort(key=lambda s: s.updated, reverse=True)
    return signals


def signals_for_cis(snapshot: Snapshot, cis: set[str]) -> list[Signal]:
    """One signal per latest line of the given CIS, whatever its date or status."""
    return sort_signals(
        [
            _signal(row, _KIND_BY_STATUS.get(row.status, "status_change"))
            for row in latest_dispo(snapshot.dispo).values()
            if row.cis in cis
        ]
    )


def signals_since(snapshot: Snapshot, since: date) -> list[Signal]:
    """One signal per (CIS, CIP13) whose latest line started or was updated on or after `since`."""
    out = []
    for row in latest_dispo(snapshot.dispo).values():
        if row.start >= since or row.updated >= since:
            kind = _KIND_BY_STATUS.get(row.status, "status_change")
            out.append(_signal(row, kind))
    return sort_signals(out)


def diff(old: Snapshot, new: Snapshot) -> list[Signal]:
    """Status changes and removals between two snapshots; appearances are covered by `signals_since`."""
    old_rows = latest_dispo(old.dispo)
    new_rows = latest_dispo(new.dispo)
    out = []
    for key, old_row in old_rows.items():
        new_row = new_rows.get(key)
        if new_row is None:
            out.append(_signal(old_row, "removed"))
        elif new_row.status != old_row.status:
            out.append(_signal(new_row, "status_change"))
    return sort_signals(out)


def with_previous_status(signals: list[Signal], old: Snapshot) -> list[Signal]:
    """Fill `previous_status` on each non-removed signal whose (CIS, CIP13) had another status in `old`."""
    old_rows = latest_dispo(old.dispo)
    out = []
    for s in signals:
        old_row = old_rows.get((s.cis, s.cip13))
        if s.kind != "removed" and old_row is not None and old_row.status != s.status:
            s = replace(s, previous_status=old_row.status)
        out.append(s)
    return out
