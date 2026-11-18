"""Check data/cases.json and the BDPM to Ph. Eur. mapping against the latest snapshot."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cases import case_substance_codes, check_case, check_mapping, load_cases, load_cep_monographs  # noqa: E402
from snapshot import latest_snapshot_dirs, load_snapshot  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    snapshot_dir = latest_snapshot_dirs(ROOT / "data" / "snapshots")[0]
    snapshot = load_snapshot(snapshot_dir)
    mapping = ROOT / "data" / "mapping" / "bdpm_to_ph_eur.csv"
    try:
        cases = load_cases(ROOT / "data" / "cases.json")
    except (OSError, ValueError, KeyError) as error:
        print(f"cases: {error}")
        return 1
    problems = [p for case in cases for p in check_case(snapshot, case)]
    monographs = load_cep_monographs(snapshot_dir / "EXPORT_WEB_CEP.txt")
    try:
        problems += check_mapping(mapping, monographs, case_substance_codes(snapshot, cases))
        with mapping.open(encoding="utf-8", newline="") as handle:
            found = {r["monograph_number"].strip() for r in csv.DictReader(handle)} & monographs
    except OSError as error:
        problems.append(f"mapping: {error}")
        found = set()
    if problems:
        print("\n".join(problems))
        return 1
    print(f"{len(cases)} cases OK, {len(found)} monographs found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
