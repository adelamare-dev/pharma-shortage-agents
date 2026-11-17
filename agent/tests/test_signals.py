from __future__ import annotations

from datetime import date

from signals import diff, signals_since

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
