"""The four demo cases (one real BDPM product per scenario) and their checks."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

from alternatives import active_substances, find_alternatives, same_substance_cis
from signals import latest_dispo
from snapshot import Snapshot

SCENARIOS = ("same_substance", "ght_transfer", "other_strength_or_form", "no_alternative")
CEP_MONOGRAPH_HEADER = "Monograph Number"


@dataclass(frozen=True)
class Case:
    scenario: str
    cis: str
    synthetic: bool
    why: str


def load_cases(path: Path) -> list[Case]:
    """Read `cases.json`; raise ValueError unless there is exactly one case per known scenario."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))["cases"]
    cases = [Case(c["scenario"], c["cis"], bool(c["synthetic"]), c["why"]) for c in raw]
    for case in cases:
        if case.scenario not in SCENARIOS:
            raise ValueError(f"unknown scenario {case.scenario!r}")
    for scenario in SCENARIOS:
        count = sum(1 for c in cases if c.scenario == scenario)
        if count != 1:
            raise ValueError(f"scenario {scenario} must have exactly one case, found {count}")
    return cases


def check_case(snapshot: Snapshot, case: Case) -> list[str]:
    """Problems that make `case` unusable on `snapshot`; empty when it is good."""
    where = f"{case.scenario}: CIS {case.cis}"
    lines = [r for r in latest_dispo(snapshot.dispo).values() if r.cis == case.cis]
    if not any(r.status in (1, 2) for r in lines):
        return [f"{where} has no availability line of status 1 or 2"]
    problems = []
    if case.scenario == "same_substance":
        if not any(a.availability == "available" for a in find_alternatives(snapshot, case.cis)):
            problems.append(f"{where} has no available same-substance alternative")
    elif case.scenario == "ght_transfer":
        if not any(r.status == 1 for r in lines):
            problems.append(f"{where} has no status 1 (shortage) line")
    elif case.scenario == "other_strength_or_form":
        if find_alternatives(snapshot, case.cis):
            problems.append(f"{where} has a same-form same-dosage alternative")
        if not same_substance_cis(snapshot, case.cis):
            problems.append(f"{where} has no other CIS with the same active substances")
    elif case.scenario == "no_alternative":
        if same_substance_cis(snapshot, case.cis):
            problems.append(f"{where} has other CIS with the same active substances")
    return problems


def load_cep_monographs(path: Path) -> frozenset[str]:
    """Monograph numbers of the CEP export (UTF-8 with BOM, tab-separated); "0" marks TSE-only rows."""
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t")
        header = next(reader)
        column = header.index(CEP_MONOGRAPH_HEADER)
        numbers = {row[column].strip() for row in reader if len(row) > column}
    numbers.discard("")
    numbers.discard("0")
    return frozenset(numbers)


def check_mapping(path: Path, monographs: frozenset[str], substance_codes: set[str]) -> list[str]:
    """Problems in the BDPM to Ph. Eur. mapping: unknown monograph, or an active substance with no row."""
    with Path(path).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    problems = [
        f"substance {r['substance_code']}: monograph {r['monograph_number']} not in the CEP export"
        for r in rows
        if r["monograph_number"].strip() not in monographs
    ]
    mapped = {r["substance_code"].strip() for r in rows}
    problems += [f"substance {code}: no mapping row" for code in sorted(substance_codes - mapped)]
    return problems


def case_substance_codes(snapshot: Snapshot, cases: list[Case]) -> set[str]:
    """Active substance codes of every case."""
    return {code for c in cases for code in active_substances(snapshot, c.cis)}
