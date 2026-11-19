"""Same-substance alternatives to a specialty in shortage.

An alternative never crosses the active-substance set: another molecule is
never proposed.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from bdpm import DispoRow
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
    return " ".join(text.casefold().split())


@dataclass(frozen=True)
class _Indexes:
    """Lookups over one snapshot, built once: rebuilding them per call costs ~0.2 s on the real data."""

    substances: dict[str, frozenset[str]]
    cis_by_substances: dict[frozenset[str], list[str]]
    dosages: dict[str, frozenset[tuple[str, str, str]]]
    latest_by_cis: dict[str, list[DispoRow]]
    group_by_cis: dict[str, str]
    substance_names: dict[str, str]


# Keyed on the Snapshot's identity (it hashes by identity): never compare Snapshots by value.
@lru_cache(maxsize=2)
def _indexes(snapshot: Snapshot) -> _Indexes:
    codes: dict[str, set[str]] = defaultdict(set)
    dosages: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
    name_counts: dict[str, Counter[str]] = defaultdict(Counter)
    for row in snapshot.compo:
        if row.nature == "SA":
            codes[row.cis].add(row.substance_code)
            name_counts[row.substance_code][row.substance] += 1
            dosages[row.cis].add((row.substance_code, _norm(row.dosage), _norm(row.reference)))
    substances = {cis: frozenset(c) for cis, c in codes.items()}
    cis_by_substances: dict[frozenset[str], list[str]] = defaultdict(list)
    for cis, subs in substances.items():
        cis_by_substances[subs].append(cis)
    latest_by_cis: dict[str, list[DispoRow]] = defaultdict(list)
    for row in latest_dispo(snapshot.dispo).values():
        latest_by_cis[row.cis].append(row)
    group_by_cis: dict[str, str] = {}
    for g in snapshot.gener:
        group_by_cis.setdefault(g.cis, g.group_id)
    return _Indexes(
        substances=substances,
        cis_by_substances=dict(cis_by_substances),
        dosages={cis: frozenset(d) for cis, d in dosages.items()},
        latest_by_cis=dict(latest_by_cis),
        group_by_cis=group_by_cis,
        # Most frequent spelling per code; a tie goes to the alphabetically first one.
        substance_names={
            code: min(counts, key=lambda name: (-counts[name], name)) for code, counts in name_counts.items()
        },
    )


def active_substances(snapshot: Snapshot, cis: str) -> frozenset[str]:
    """Substance codes of the active-substance (`SA`) rows of `cis`."""
    return _indexes(snapshot).substances.get(cis, frozenset())


def substance_group(snapshot: Snapshot, cis: str) -> tuple[str, str]:
    """`(key, label)` of the active-substance group of `cis`.

    The key is the sorted substance codes joined by "+", so every specialty with the same active-substance
    set shares it; a CIS without any `SA` row is its own group. The label names each code with its most
    frequent spelling across the snapshot.
    """
    index = _indexes(snapshot)
    codes = sorted(index.substances.get(cis, ()))
    if codes:
        return "+".join(codes), " + ".join(index.substance_names[c] for c in codes)
    specialty = snapshot.specialties.get(cis)
    return f"cis:{cis}", specialty.name if specialty else f"CIS {cis}"


def same_substance_cis(snapshot: Snapshot, cis: str) -> list[str]:
    """Every other CIS with exactly the same active-substance set, whatever its form or dosage."""
    index = _indexes(snapshot)
    target = index.substances.get(cis)
    if not target:
        return []
    return sorted(other for other in index.cis_by_substances[target] if other != cis)


def _availability(lines: list[DispoRow]) -> Literal["available", "tension"] | None:
    """None means excluded: every presentation is in shortage (status 1) or discontinued (status 3).

    Lines are the latest ones per presentation. A line without CIP13 covers all presentations.
    """
    if any(r.status in (1, 3) and r.cip13 is None for r in lines):
        return None
    if any(r.status == 2 or (r.status in (1, 3) and r.cip13 is not None) for r in lines):
        return "tension"
    return "available"


def find_alternatives(snapshot: Snapshot, cis: str) -> list[Alternative]:
    """Same active substances, same form, dosage and dosage reference, different holder, not in full shortage or discontinued."""
    target = snapshot.specialties.get(cis)
    candidates = same_substance_cis(snapshot, cis)
    if target is None or not candidates:
        return []
    index = _indexes(snapshot)
    dosages = index.dosages
    target_form = _norm(target.form)
    target_holder = _norm(target.holder)

    out = []
    for other in candidates:
        spec = snapshot.specialties.get(other)
        if spec is None or _norm(spec.form) != target_form or _norm(spec.holder) == target_holder:
            continue
        if dosages.get(other) != dosages.get(cis):
            continue
        availability = _availability(index.latest_by_cis.get(other, []))
        if availability is None:
            continue
        out.append(
            Alternative(
                cis=other,
                name=spec.name,
                holder=spec.holder,
                kind="same_substance",
                availability=availability,
                generic_group=index.group_by_cis.get(other),
            )
        )
    out.sort(key=lambda a: (a.availability != "available", a.name, a.cis))
    return out
