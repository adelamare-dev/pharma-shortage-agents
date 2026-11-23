from __future__ import annotations

from datetime import date

from signals import diff, signals_since, with_previous_status

from .builders import dispo, snap


def test_signals_since_keeps_latest_line_per_cis_cip():
    s = snap(
        [
            dispo("1", 2, "A", start=date(2026, 11, 5), updated=date(2026, 11, 5)),
            dispo("1", 1, "A", start=date(2026, 11, 5), updated=date(2026, 11, 9)),
        ]
    )
    out = signals_since(s, date(2026, 11, 3))
    assert len(out) == 1
    assert out[0].kind == "new_shortage"
    assert out[0].updated == date(2026, 11, 9)


def test_signals_since_does_not_resurface_superseded_line():
    s = snap(
        [
            dispo("1", 1, None, start=date(2026, 11, 5), updated=date(2026, 11, 5)),
            dispo("1", 4, None, start=date(2026, 1, 1), updated=date(2026, 2, 1)),
        ]
    )
    out = signals_since(s, date(2026, 11, 3))
    assert [x.kind for x in out] == ["new_shortage"]
    s2 = snap(
        [
            dispo("1", 1, None, start=date(2026, 11, 5), updated=date(2026, 11, 5)),
            dispo("1", 4, None, start=date(2026, 1, 1), updated=date(2026, 11, 8)),
        ]
    )
    # Latest line is the back-in-stock one: the older shortage line does not resurface.
    assert [x.kind for x in signals_since(s2, date(2026, 11, 3))] == ["back_in_stock"]
    s4 = snap(
        [
            dispo("1", 1, None, start=date(2026, 1, 1), updated=date(2026, 11, 5)),
            dispo("1", 4, None, start=date(2026, 1, 1), updated=date(2026, 2, 1)),
        ]
    )
    # The newer line (status 1) wins; the stale status 4 line is ignored.
    assert [x.kind for x in signals_since(s4, date(2026, 11, 3))] == ["new_shortage"]
    s5 = snap(
        [
            dispo("1", 1, None, start=date(2026, 1, 1), updated=date(2026, 1, 5)),
            dispo("1", 4, None, start=date(2026, 1, 1), updated=date(2026, 2, 1)),
        ]
    )
    assert signals_since(s5, date(2026, 11, 3)) == []


def test_signals_since_maps_status_to_kind():
    s = snap([dispo(str(i), i, None, updated=date(2026, 11, 10)) for i in (1, 2, 3, 4)])
    kinds = {x.cis: x.kind for x in signals_since(s, date(2026, 11, 3))}
    assert kinds == {"1": "new_shortage", "2": "new_tension", "3": "discontinued", "4": "back_in_stock"}


def test_signals_since_excludes_older_than_since():
    s = snap(
        [
            dispo("1", 1, None, start=date(2026, 10, 1), updated=date(2026, 10, 2)),
            dispo("2", 1, None, start=date(2026, 11, 3), updated=date(2026, 11, 3)),
        ]
    )
    assert [x.cis for x in signals_since(s, date(2026, 11, 3))] == ["2"]


def test_signals_since_start_alone_qualifies_and_sorts_deterministically():
    s = snap(
        [
            dispo("2", 1, "B", start=date(2026, 11, 4), updated=date(2026, 11, 4)),
            dispo("2", 1, None, start=date(2026, 11, 4), updated=date(2026, 11, 4)),
            dispo("1", 1, None, start=date(2026, 11, 4), updated=date(2026, 11, 4)),
            dispo("3", 1, None, start=date(2026, 11, 8), updated=date(2026, 11, 8)),
        ]
    )
    out = signals_since(s, date(2026, 11, 3))
    assert [(x.cis, x.cip13) for x in out] == [("3", None), ("1", None), ("2", None), ("2", "B")]


def test_signals_carry_synthetic_flag_and_url():
    s = snap([dispo("1", 1, None, updated=date(2026, 11, 10), synthetic=True)])
    (sig,) = signals_since(s, date(2026, 11, 3))
    assert sig.synthetic is True
    assert sig.ansm_url == "https://ansm.example/1"
    assert sig.label == "status 1"


def test_diff_reports_status_change_and_removed():
    old = snap(
        [
            dispo("1", 2, "A", updated=date(2026, 11, 1)),
            dispo("2", 1, None, updated=date(2026, 11, 1)),
            dispo("3", 1, None, updated=date(2026, 11, 1)),
        ]
    )
    new = snap(
        [
            dispo("1", 1, "A", updated=date(2026, 11, 8)),
            dispo("3", 1, None, updated=date(2026, 11, 1)),
            dispo("4", 1, None, updated=date(2026, 11, 8)),
        ]
    )
    out = diff(old, new)
    by_cis = {x.cis: x for x in out}
    assert set(by_cis) == {"1", "2"}
    assert by_cis["1"].kind == "status_change"
    assert by_cis["1"].status == 1
    assert by_cis["1"].updated == date(2026, 11, 8)
    assert by_cis["2"].kind == "removed"
    assert by_cis["2"].status == 1
    assert [x.cis for x in out] == ["1", "2"]


def test_with_previous_status_fills_a_changed_status():
    old = snap([dispo("1", 2, None), dispo("2", 1, "3400930000002")])
    new = snap(
        [
            dispo("1", 1, None, updated=date(2026, 11, 10)),
            dispo("2", 4, "3400930000002", updated=date(2026, 11, 10)),
        ]
    )
    out = with_previous_status(signals_since(new, date(2026, 11, 3)), old)
    assert {s.cis: s.previous_status for s in out} == {"1": 2, "2": 1}


def test_with_previous_status_leaves_unchanged_and_unknown_keys_alone():
    old = snap([dispo("1", 1, None), dispo("2", 2, "3400930000002")])
    new = snap(
        [
            dispo("1", 1, None, updated=date(2026, 11, 10)),
            dispo("2", 2, None, updated=date(2026, 11, 10)),
            dispo("3", 1, None, updated=date(2026, 11, 10)),
        ]
    )
    found = signals_since(new, date(2026, 11, 3))
    out = with_previous_status(found, old)
    # Same status, a presentation the old snapshot lacks (cip13 differs) and a new CIS: nothing is filled.
    assert [s.previous_status for s in out] == [None, None, None]
    assert [(s.cis, s.cip13) for s in out] == [(s.cis, s.cip13) for s in found]


def test_with_previous_status_skips_removed_signals():
    old = snap([dispo("1", 1, None), dispo("2", 2, None)])
    new = snap([dispo("2", 1, None, updated=date(2026, 11, 10))])
    found = diff(old, new) + signals_since(new, date(2026, 11, 3))
    out = with_previous_status(found, old)
    by_cis = {s.cis: s for s in out}
    assert by_cis["1"].kind == "removed" and by_cis["1"].previous_status is None
    assert by_cis["2"].previous_status == 2
