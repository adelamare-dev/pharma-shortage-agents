from __future__ import annotations

from datetime import date

from alternatives import active_substances, find_alternatives, same_substance_cis, substance_group
from bdpm import CompoRow, GenerRow

from .builders import dispo, sa, snap, spec


def _base():
    compo = [
        sa("A", "amox"), sa("A", "clav", "125 mg"),
        sa("B", "amox"),
        sa("C", "amox"), sa("C", "clav", "125 mg"),
    ]
    specs = [spec("A", "AUGMENTIN", "Lab One"), spec("B", "AMOX", "Lab Two"), spec("C", "CLAVAMOX", "Lab Three")]
    return compo, specs


def test_active_substances_only_sa_rows():
    compo, specs = _base()
    compo.append(CompoRow(cis="A", form="x", substance_code="ft", substance="FT", dosage="1", nature="FT"))
    assert active_substances(snap(compo=compo, specialties=specs), "A") == frozenset({"amox", "clav"})


def test_alternatives_require_same_active_substance_set():
    compo, specs = _base()
    out = find_alternatives(snap(compo=compo, specialties=specs), "A")
    assert [a.cis for a in out] == ["C"]
    assert out[0].kind == "same_substance"
    assert out[0].availability == "available"
    assert out[0].holder == "Lab Three"


def test_alternative_in_full_shortage_is_excluded():
    compo, specs = _base()
    s = snap([dispo("C", 1, None)], compo, specs)
    assert find_alternatives(s, "A") == []


def test_alternative_with_one_presentation_short_is_tension():
    compo, specs = _base()
    s = snap([dispo("C", 1, "3400000000001")], compo, specs)
    assert [a.availability for a in find_alternatives(s, "A")] == ["tension"]


def test_discontinued_alternative_is_excluded():
    compo, specs = _base()
    s = snap([dispo("C", 3, None)], compo, specs)
    assert find_alternatives(s, "A") == []


def test_alternative_with_one_presentation_discontinued_is_tension():
    compo, specs = _base()
    s = snap([dispo("C", 3, "3400000000001")], compo, specs)
    assert [a.availability for a in find_alternatives(s, "A")] == ["tension"]


def test_same_dosage_with_different_reference_is_not_an_alternative():
    compo = [sa("A", "x", "10 mg", "1 ml"), sa("B", "x", "10 mg", "10 ml"), sa("C", "x", "10 mg", " 1  ML ")]
    specs = [spec("A", "AA", "Lab One"), spec("B", "BB", "Lab Two"), spec("C", "CC", "Lab Three")]
    assert [a.cis for a in find_alternatives(snap(compo=compo, specialties=specs), "A")] == ["C"]


def test_alternative_status_2_is_tension():
    compo, specs = _base()
    s = snap([dispo("C", 2, None)], compo, specs)
    assert [a.availability for a in find_alternatives(s, "A")] == ["tension"]


def test_later_back_in_stock_line_clears_earlier_shortage():
    compo, specs = _base()
    s = snap(
        [
            dispo("C", 1, None, updated=date(2026, 5, 1)),
            dispo("C", 4, None, updated=date(2026, 9, 1)),
        ],
        compo,
        specs,
    )
    assert [a.availability for a in find_alternatives(s, "A")] == ["available"]


def test_same_holder_is_not_an_alternative():
    compo, specs = _base()
    specs[2] = spec("C", "CLAVAMOX", "  lab   ONE ")
    assert find_alternatives(snap(compo=compo, specialties=specs), "A") == []


def test_different_form_or_dosage_is_not_an_alternative():
    compo, specs = _base()
    specs[2] = spec("C", "CLAVAMOX", "Lab Three", form="poudre")
    assert find_alternatives(snap(compo=compo, specialties=specs), "A") == []
    compo2, specs2 = _base()
    compo2 = [c for c in compo2 if c.cis != "C"] + [sa("C", "amox", "1 g"), sa("C", "clav", "125 mg")]
    assert find_alternatives(snap(compo=compo2, specialties=specs2), "A") == []


def test_form_and_dosage_compare_after_normalisation():
    compo, specs = _base()
    specs[2] = spec("C", "CLAVAMOX", "Lab Three", form="Comprime  PELLICULE")
    compo = [c for c in compo if c.cis != "C"] + [sa("C", "amox", "500  MG"), sa("C", "clav", "125 mg")]
    assert [a.cis for a in find_alternatives(snap(compo=compo, specialties=specs), "A")] == ["C"]


def test_candidate_missing_from_specialties_is_skipped():
    compo, specs = _base()
    assert find_alternatives(snap(compo=compo, specialties=specs[:2]), "A") == []


def test_alternatives_sorted_available_first_then_name_then_cis():
    compo = [sa(c, "amox") for c in "ABCDE"]
    specs = [spec(c, n, f"Lab {c}") for c, n in zip("ABCDE", ["X", "Z", "Y", "Y", "W"])]
    s = snap([dispo("E", 2, None)], compo, specs)
    out = find_alternatives(s, "A")
    assert [(a.cis, a.availability) for a in out] == [
        ("C", "available"), ("D", "available"), ("B", "available"), ("E", "tension"),
    ]


def test_generic_group_is_reported():
    compo, specs = _base()
    s = snap(compo=compo, specialties=specs, gener=[GenerRow("G1", "label", "C", 0), GenerRow("G2", "l", "C", 0)])
    assert find_alternatives(s, "A")[0].generic_group == "G1"
    assert find_alternatives(snap(compo=compo, specialties=specs), "A")[0].generic_group is None


def test_same_substance_cis_ignores_form_and_dosage():
    compo, specs = _base()
    compo = [c for c in compo if c.cis != "C"] + [sa("C", "amox", "1 g"), sa("C", "clav", "9 mg")]
    s = snap(compo=compo, specialties=specs)
    assert same_substance_cis(s, "A") == ["C"]
    assert same_substance_cis(s, "B") == []
    assert same_substance_cis(s, "unknown") == []


def _named(cis: str, code: str, name: str) -> CompoRow:
    return CompoRow(cis=cis, form="x", substance_code=code, substance=name, dosage="1", nature="SA", reference="r")


def test_substance_group_key_is_the_sorted_sa_codes():
    compo = [sa("A", "200"), sa("A", "100")]
    assert substance_group(snap(compo=compo), "A")[0] == "100+200"


def test_substance_group_label_uses_the_most_frequent_name_per_code():
    compo = [
        _named("A", "100", "QUETIAPINE (FUMARATE DE)"),
        _named("B", "100", "QUETIAPINE (FUMARATE DE)"),
        _named("C", "100", "QUETIAPINE (HEMIFUMARATE DE)"),
    ]
    s = snap(compo=compo)
    assert [substance_group(s, c)[1] for c in "ABC"] == ["QUETIAPINE (FUMARATE DE)"] * 3


def test_substance_group_combination_label_joins_names():
    compo = [_named("A", "200", "ACIDE CLAVULANIQUE"), _named("A", "100", "AMOXICILLINE")]
    assert substance_group(snap(compo=compo), "A") == ("100+200", "AMOXICILLINE + ACIDE CLAVULANIQUE")


def test_substance_group_without_sa_is_its_own_group():
    s = snap(specialties=[spec("A", "ALPHA", "Lab One")])
    assert substance_group(s, "A") == ("cis:A", "ALPHA")
    assert substance_group(s, "B") == ("cis:B", "CIS B")

