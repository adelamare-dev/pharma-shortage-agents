"""Demo case selection: rules per scenario, one case per scenario, monograph mapping."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cases import Case, check_case, check_mapping, load_cases, load_cep_monographs
from .builders import dispo, sa, snap, spec

SCENARIOS = ["same_substance", "ght_transfer", "other_strength_or_form", "no_alternative"]


def _case(scenario: str, cis: str = "1") -> Case:
    return Case(scenario=scenario, cis=cis, synthetic=False, why="demo")


def _same_substance_snapshot(other_status: int | None = None):
    rows = [dispo("1", 1)]
    if other_status is not None:
        rows.append(dispo("2", other_status))
    return snap(
        dispo_rows=rows,
        compo=[sa("1", "s1"), sa("2", "s1")],
        specialties=[spec("1", "A", "H1"), spec("2", "B", "H2")],
    )


def test_same_substance_ok_with_available_alternative():
    assert check_case(_same_substance_snapshot(), _case("same_substance")) == []


def test_same_substance_without_available_alternative_is_reported():
    problems = check_case(_same_substance_snapshot(other_status=1), _case("same_substance"))
    assert len(problems) == 1
    assert "same_substance" in problems[0] and "CIS 1" in problems[0]


def test_case_without_shortage_line_is_reported():
    s = snap(
        dispo_rows=[dispo("1", 4)],
        compo=[sa("1", "s1"), sa("2", "s1")],
        specialties=[spec("1", "A", "H1"), spec("2", "B", "H2")],
    )
    problems = check_case(s, _case("same_substance"))
    assert any("same_substance" in p and "CIS 1" in p for p in problems)


def test_ght_transfer_needs_status_1():
    ok = snap(dispo_rows=[dispo("1", 1)])
    assert check_case(ok, _case("ght_transfer")) == []
    tension = snap(dispo_rows=[dispo("1", 2)])
    problems = check_case(tension, _case("ght_transfer"))
    assert len(problems) == 1 and "ght_transfer" in problems[0]


def test_other_strength_or_form_ok_when_only_other_dosage_exists():
    s = snap(
        dispo_rows=[dispo("1", 2)],
        compo=[sa("1", "s1", dosage="500 mg"), sa("2", "s1", dosage="1 g")],
        specialties=[spec("1", "A", "H1"), spec("2", "B", "H2")],
    )
    assert check_case(s, _case("other_strength_or_form")) == []


def test_other_strength_or_form_reported_when_alternative_exists_or_no_sibling():
    with_alt = _same_substance_snapshot()
    problems = check_case(with_alt, _case("other_strength_or_form"))
    assert len(problems) == 1 and "other_strength_or_form" in problems[0]
    alone = snap(dispo_rows=[dispo("1", 1)], compo=[sa("1", "s1")], specialties=[spec("1", "A", "H1")])
    assert len(check_case(alone, _case("other_strength_or_form"))) == 1


def test_no_alternative_rule():
    alone = snap(dispo_rows=[dispo("1", 1)], compo=[sa("1", "s1")], specialties=[spec("1", "A", "H1")])
    assert check_case(alone, _case("no_alternative")) == []
    problems = check_case(_same_substance_snapshot(), _case("no_alternative"))
    assert len(problems) == 1 and "no_alternative" in problems[0]


def _write_cases(path: Path, scenarios: list[str]) -> Path:
    cases = [{"scenario": s, "cis": "1", "synthetic": False, "why": "w"} for s in scenarios]
    path.write_text(json.dumps({"cases": cases}), encoding="utf-8")
    return path


def test_exactly_one_case_per_scenario(tmp_path):
    good = _write_cases(tmp_path / "good.json", SCENARIOS)
    assert [c.scenario for c in load_cases(good)] == SCENARIOS
    with pytest.raises(ValueError, match="no_alternative"):
        load_cases(_write_cases(tmp_path / "missing.json", SCENARIOS[:3]))
    with pytest.raises(ValueError, match="ght_transfer"):
        load_cases(_write_cases(tmp_path / "dup.json", SCENARIOS + ["ght_transfer"]))
    with pytest.raises(ValueError, match="bogus"):
        load_cases(_write_cases(tmp_path / "unknown.json", SCENARIOS + ["bogus"]))


def _cep_export(path: Path) -> Path:
    header = "Monograph Number\tSubstance\tType CEP\tHolder\tSPOR\tNumber\tIssue\tStatus CEP\tRenewal\tEnd\tClosure"
    rows = [
        "0\tTSE only substance\tTSE\tX\t\tR0\t01/01/2001\tWithdrawn by Holder\t\t\t",
        "260\tAmoxicillin trihydrate\tChemical\tY\t\tR1\t01/01/2010\tValid\t\t\t",
        "391\tParacetamol\tChemical\tZ\t\tR1\t01/01/2010\tValid\t\t\t",
    ]
    path.write_bytes(("\r\n".join([header, *rows]) + "\r\n").encode("utf-8-sig"))
    return path


def test_load_cep_monographs_ignores_tse_zero(tmp_path):
    assert load_cep_monographs(_cep_export(tmp_path / "cep.txt")) == frozenset({"260", "391"})


def test_mapping_monographs_exist_in_cep_export(tmp_path):
    monographs = load_cep_monographs(_cep_export(tmp_path / "cep.txt"))
    mapping = tmp_path / "map.csv"
    mapping.write_text(
        "substance_code,bdpm_substance,monograph_number,cep_substance\n"
        "1,AMOXICILLINE,260,Amoxicillin trihydrate\n"
        "2,PARACETAMOL,391,Paracetamol\n",
        encoding="utf-8",
    )
    assert check_mapping(mapping, monographs, {"1", "2"}) == []
    mapping.write_text(
        "substance_code,bdpm_substance,monograph_number,cep_substance\n1,AMOXICILLINE,999,Nope\n",
        encoding="utf-8",
    )
    problems = check_mapping(mapping, monographs, {"1", "2"})
    assert any("999" in p for p in problems)
    assert any("2" in p and "no mapping" in p for p in problems)
