"""Same-substance alternatives to a specialty in shortage.

An alternative never crosses the active-substance set: another molecule is
never proposed.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from signals import latest_dispo
from snapshot import Snapshot


@dataclass(frozen=True)
class Alternative:
    cis: str
    name: str
    holder: str
    kind: Literal["same_substance"]
    availability: Literal["available", "tension"]
    generic_group: str | None


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def _substance_index(snapshot: Snapshot) -> dict[str, frozenset[str]]:
    codes: dict[str, set[str]] = defaultdict(set)
    for row in snapshot.compo:
        if row.nature == "SA":
            codes[row.cis].add(row.substance_code)
    return {cis: frozenset(c) for cis, c in codes.items()}


def active_substances(snapshot: Snapshot, cis: str) -> frozenset[str]:
    """Substance codes of the active-substance (`SA`) rows of `cis`."""
    return frozenset(r.substance_code for r in snapshot.compo if r.cis == cis and r.nature == "SA")


def same_substance_cis(snapshot: Snapshot, cis: str) -> list[str]:
    """Every other CIS with exactly the same active-substance set, whatever its form or dosage."""
    index = _substance_index(snapshot)
    target = index.get(cis)
    if not target:
        return []
    return sorted(other for other, subs in index.items() if other != cis and subs == target)


def _dosage_index(snapshot: Snapshot) -> dict[str, frozenset[tuple[str, str]]]:
    out: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for row in snapshot.compo:
        if row.nature == "SA":
            out[row.cis].add((row.substance_code, _norm(row.dosage)))
    return {cis: frozenset(d) for cis, d in out.items()}


def _availability(lines: list) -> Literal["available", "tension"] | None:
    """None means excluded (a full shortage); lines are the latest ones per presentation."""
    if any(r.status == 1 and r.cip13 is None for r in lines):
        return None
    if any(r.status == 2 or (r.status == 1 and r.cip13 is not None) for r in lines):
        return "tension"
    return "available"


def find_alternatives(snapshot: Snapshot, cis: str) -> list[Alternative]:
    """Same active substances, same form and dosage, different holder, not in full shortage."""
    target = snapshot.specialties.get(cis)
    candidates = same_substance_cis(snapshot, cis)
    if target is None or not candidates:
        return []
    dosages = _dosage_index(snapshot)
    target_form = _norm(target.form)
    target_holder = _norm(target.holder)
    latest_by_cis: dict[str, list] = defaultdict(list)
    for row in latest_dispo(snapshot.dispo).values():
        latest_by_cis[row.cis].append(row)
    group_by_cis: dict[str, str] = {}
    for g in snapshot.gener:
        group_by_cis.setdefault(g.cis, g.group_id)

    out = []
    for other in candidates:
        spec = snapshot.specialties.get(other)
        if spec is None or _norm(spec.form) != target_form or _norm(spec.holder) == target_holder:
            continue
        if dosages.get(other) != dosages.get(cis):
            continue
        availability = _availability(latest_by_cis.get(other, []))
        if availability is None:
            continue
        out.append(
            Alternative(
                cis=other,
                name=spec.name,
                holder=spec.holder,
                kind="same_substance",
                availability=availability,
                generic_group=group_by_cis.get(other),
            )
        )
    out.sort(key=lambda a: (a.availability != "available", a.name, a.cis))
    return out
