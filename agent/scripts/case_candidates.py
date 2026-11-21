"""Print up to 3 real candidate CIS per demo scenario from the latest snapshot."""

from __future__ import annotations

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from alternatives import active_substances, find_alternatives, same_substance_cis  # noqa: E402
from cases import SCENARIOS, Case, check_case  # noqa: E402
from signals import latest_dispo  # noqa: E402
from snapshot import Snapshot, latest_snapshot_dirs, load_snapshot  # noqa: E402

MAX_CANDIDATES = 3


def candidates(snapshot: Snapshot, scenario: str) -> list[str]:
    """CIS for which `check_case` finds no problem, MITM first, status 1 before 2, then name."""
    latest = latest_dispo(snapshot.dispo)
    statuses: dict[str, set[int]] = {}
    for row in latest.values():
        statuses.setdefault(row.cis, set()).add(row.status)
    found = []
    for cis, present in statuses.items():
        spec = snapshot.specialties.get(cis)
        if spec is None or not (present & {1, 2}):
            continue
        if check_case(snapshot, Case(scenario, cis, False, "")):
            continue
        found.append((cis not in snapshot.mitm, 1 not in present, spec.name, cis))
    return [cis for *_, cis in sorted(found)[:MAX_CANDIDATES]]


def _full_presentation_out(snapshot: Snapshot, cis: str) -> bool:
    return any(
        r.cis == cis and r.cip13 is None and r.status in (1, 3) for r in latest_dispo(snapshot.dispo).values()
    )


def describe(snapshot: Snapshot, cis: str, scenario: str) -> str:
    spec = snapshot.specialties[cis]
    latest = latest_dispo(snapshot.dispo).values()
    statuses = sorted({r.status for r in latest if r.cis == cis})
    siblings = same_substance_cis(snapshot, cis)
    available = [a for a in find_alternatives(snapshot, cis) if a.availability == "available"]
    subs = {r.substance_code: r.substance for r in snapshot.compo if r.cis == cis and r.nature == "SA"}
    substances = "; ".join(f"{code} {subs[code]}" for code in sorted(active_substances(snapshot, cis)))
    line = (
        f"  CIS {cis} | {spec.name} | {spec.holder} | status {statuses} | "
        f"MITM {'yes' if cis in snapshot.mitm else 'no'} | available alternatives {len(available)} | "
        f"same-substance CIS {len(siblings)}"
    )
    if scenario == "other_strength_or_form":
        usable = sum(1 for other in siblings if not _full_presentation_out(snapshot, other))
        line += f" (not fully out: {usable})"
    return f"{line}\n    substances: {substances}"


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    snapshot = load_snapshot(latest_snapshot_dirs(Path(__file__).resolve().parents[2] / "data" / "snapshots")[0])
    print(f"Snapshot {snapshot.date}")
    for scenario in SCENARIOS:
        found = candidates(snapshot, scenario)
        print(f"\n[{scenario}] {len(found)} candidate(s)")
        for cis in found:
            print(describe(snapshot, cis, scenario))


if __name__ == "__main__":
    main()
