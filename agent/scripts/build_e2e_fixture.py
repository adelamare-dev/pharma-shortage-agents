"""Cut a small, frozen two-snapshot fixture for the browser e2e suite out of a real BDPM snapshot.

Only the CIS the scenarios touch are kept (the demo cases, the alternative the stubs cite, a
foreign CIS, every CIS sharing an active substance with them and every member of their generic
groups), so the suite no longer depends on the data collected each month. Lines are filtered as
bytes: cp1252 and CRLF are preserved and the output is deterministic.

The newer snapshot differs from the older one by exactly two availability lines: one moves from
status 2 to status 1 and one is dropped, so `diff` has a status change and a removal to show.

Run from `agent/`:
`uv run python scripts/build_e2e_fixture.py --source ../data/snapshots/2026-11-17 --out ../e2e/fixtures/snapshots --cases ../data/cases.json`
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

# The demo cases, the alternative the stubs cite (66539322) and a foreign CIS (61673890).
SEED_CIS = frozenset({"65652406", "62308535", "69608841", "60996403", "66539322", "61673890"})

FILES = (
    "CIS_bdpm.txt",
    "CIS_COMPO_bdpm.txt",
    "CIS_GENER_bdpm.txt",
    "CIS_CIP_Dispo_Spec.txt",
    "CIS_MITM.txt",
)
DISPO = "CIS_CIP_Dispo_Spec.txt"
OLD_DATE, OLD_SOURCE_UPDATED = "2026-11-17", "2026-11-03"
NEW_DATE, NEW_SOURCE_UPDATED = "2026-11-24", "2026-11-10"
NEW_UPDATED = b"24/11/2026"
SHORTAGE_LABEL = b"Rupture de stock"

Key = tuple[str, str | None]


@dataclass(frozen=True)
class FixtureReport:
    kept_cis: frozenset[str]
    changed: Key
    removed: Key


def _lines(data: bytes) -> list[bytes]:
    """Split on LF only, keeping each terminator (CRLF stays intact)."""
    pieces = data.split(b"\n")
    lines = [piece + b"\n" for piece in pieces[:-1]]
    if pieces[-1]:
        lines.append(pieces[-1])
    return lines


def _field(line: bytes, index: int) -> bytes:
    cols = line.split(b"\t")
    return cols[index].strip() if index < len(cols) else b""


def _cis_index(name: str) -> int:
    return 2 if name == "CIS_GENER_bdpm.txt" else 0


def _kept_cis(source: Path) -> frozenset[str]:
    compo = _lines((source / "CIS_COMPO_bdpm.txt").read_bytes())
    seed_substances = {
        _field(line, 2) for line in compo if _field(line, 0).decode("ascii", "replace") in SEED_CIS
    }
    kept = set(SEED_CIS)
    for line in compo:
        if _field(line, 2) in seed_substances:
            kept.add(_field(line, 0).decode("ascii", "replace"))
    gener = _lines((source / "CIS_GENER_bdpm.txt").read_bytes())
    groups = {_field(line, 0) for line in gener if _field(line, 2).decode("ascii", "replace") in kept}
    for line in gener:
        if _field(line, 0) in groups:
            kept.add(_field(line, 2).decode("ascii", "replace"))
    return frozenset(kept)


def _filter(data: bytes, name: str, kept: frozenset[str]) -> list[bytes]:
    index = _cis_index(name)
    return [line for line in _lines(data) if _field(line, index).decode("ascii", "replace") in kept]


def _key(line: bytes) -> Key:
    cip13 = _field(line, 1).decode("ascii", "replace")
    return (_field(line, 0).decode("ascii", "replace"), cip13 or None)


def _sort_key(key: Key) -> tuple[str, str]:
    return (key[0], key[1] or "")


def _updated(line: bytes) -> datetime:
    return datetime.strptime(_field(line, 5).decode("ascii"), "%d/%m/%Y")


def _latest_lines(lines: list[bytes]) -> dict[Key, int]:
    """Index of the line `latest_dispo` would keep per key: latest `updated`, the later row on a tie."""
    latest: dict[Key, int] = {}
    for position, line in enumerate(lines):
        key = _key(line)
        kept = latest.get(key)
        if kept is None or _updated(line) >= _updated(lines[kept]):
            latest[key] = position
    return latest


def _newer_dispo(lines: list[bytes]) -> tuple[list[bytes], Key, Key]:
    latest = _latest_lines(lines)
    outside = sorted((k for k in latest if k[0] not in SEED_CIS), key=_sort_key)
    changed = next((k for k in outside if int(_field(lines[latest[k]], 2)) == 2), None)
    removed = next((k for k in outside if int(_field(lines[latest[k]], 2)) in (3, 4)), None)
    if changed is None:
        raise ValueError("no status 2 line outside the seed CIS among the kept CIS")
    if removed is None:
        raise ValueError("no status 3 or 4 line outside the seed CIS among the kept CIS")
    cols = lines[latest[changed]].split(b"\t")
    cols[2], cols[3], cols[5] = b"1", SHORTAGE_LABEL, NEW_UPDATED
    out = list(lines)
    out[latest[changed]] = b"\t".join(cols)
    return [line for line in out if _key(line) != removed], changed, removed


def _write_snapshot(
    out: Path, files: dict[str, bytes], snapshot_date: str, source_updated: str
) -> None:
    out.mkdir(parents=True)
    hashes: dict[str, str] = {}
    for name in FILES:
        (out / name).write_bytes(files[name])
        hashes[name] = hashlib.sha256(files[name]).hexdigest()
    manifest = {"snapshotDate": snapshot_date, "sourceUpdated": source_updated, "files": hashes}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")


def build_fixture(source: Path, out_root: Path, cases_file: Path) -> FixtureReport:
    """Write both dated snapshots under `out_root` and a copy of `cases_file` beside them."""
    source, out_root = Path(source), Path(out_root)
    kept = _kept_cis(source)
    older = {name: b"".join(_filter((source / name).read_bytes(), name, kept)) for name in FILES}
    newer_lines, changed, removed = _newer_dispo(_filter((source / DISPO).read_bytes(), DISPO, kept))
    newer = {**older, DISPO: b"".join(newer_lines)}
    for date_name in (OLD_DATE, NEW_DATE):
        if (out_root / date_name).exists():
            shutil.rmtree(out_root / date_name)
    _write_snapshot(out_root / OLD_DATE, older, OLD_DATE, OLD_SOURCE_UPDATED)
    _write_snapshot(out_root / NEW_DATE, newer, NEW_DATE, NEW_SOURCE_UPDATED)
    (out_root.parent / "cases.json").write_bytes(Path(cases_file).read_bytes())
    return FixtureReport(kept_cis=kept, changed=changed, removed=removed)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    args = parser.parse_args()
    report = build_fixture(args.source, args.out, args.cases)
    print(
        f"kept {len(report.kept_cis)} CIS, "
        f"changed {report.changed[0]}/{report.changed[1]}, "
        f"removed {report.removed[0]}/{report.removed[1]}"
    )


if __name__ == "__main__":
    main()
