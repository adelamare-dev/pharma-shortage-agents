from __future__ import annotations

import json
from pathlib import Path

import pytest

from figure_guard import CORRECTION, backing, extract_figures, mark, provenance, unverified

CASES = json.loads(
    (Path(__file__).parent / "data" / "figure_cases.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_shared_cases(case):
    b = backing(case["tools"], case.get("snapshot", {}), case["userText"])
    found = unverified(case["text"], b)
    assert [f.raw for f in found] == case["expectUnverified"]


def test_extract_kinds_and_values():
    figs = extract_figures("$1.1M, 12.5% and 42 employees, ($1,850)")
    assert [(f.raw, f.kind, f.value) for f in figs] == [
        ("$1.1M", "money", 1_100_000),
        ("12.5%", "percent", 12.5),
        ("42 employees", "count", 42),
        ("($1,850)", "money", 1850),
    ]


def test_mark_wraps_only_the_given_figures():
    text = "Cash is $43,000 and $430,000."
    figs = [f for f in extract_figures(text) if f.raw == "$43,000"]
    assert mark(text, figs) == "Cash is ⟦unverified:$43,000⟧ and $430,000."


def test_mark_is_stable_on_a_marked_text():
    text = "Cash is ⟦unverified:$43,000⟧."
    assert mark(text, extract_figures(text)) == text


def test_an_eight_digit_amount_is_marked_once():
    text = "Cost is USD12345678."
    assert mark(text, extract_figures(text)) == "Cost is ⟦unverified:USD12345678⟧."


def test_correction_names_the_figures():
    assert "$43,000, 12%" in CORRECTION.format(raws="$43,000, 12%")


def test_corrections_ask_for_exact_figures_and_a_reply_that_reads_as_the_first():
    low = CORRECTION.format(raws="$1").lower()
    assert "$1" in low
    assert "as if it were the first" in low
    assert "apolog" in low
    assert "this check" in low
    assert "exactly as a tool returned" in CORRECTION.lower()
    assert "no rounding of your own" in CORRECTION.lower()


def test_provenance_names_the_first_source_that_holds_the_value():
    sources = [("get_shortage", '{"cis":"10000100"}'), ("list_alternatives", '[{"cis":"10000200"}]')]
    assert provenance("Consider CIS 10000200.", sources) == [{"raw": "10000200", "source": "list_alternatives"}]


def test_a_value_in_two_sources_goes_to_the_first():
    sources = [("get_shortage", '{"cis":"10000200"}'), ("list_alternatives", '[{"cis":"10000200"}]')]
    assert provenance("Consider CIS 10000200.", sources) == [{"raw": "10000200", "source": "get_shortage"}]


def test_a_repeated_value_has_one_entry_in_reading_order():
    sources = [("get_shortage", '{"cis":"10000100","n":42}'), ("list_alternatives", '[{"cis":"10000200"}]')]
    text = "CIS 10000200, then 10000100, then 10000200 again, 42%."
    assert provenance(text, sources) == [
        {"raw": "10000200", "source": "list_alternatives"},
        {"raw": "10000100", "source": "get_shortage"},
    ]


def test_a_marked_value_has_no_provenance():
    assert provenance("⟦unverified:10000200⟧", [("get_shortage", '{"cis": "10000200"}')]) == []


def test_a_value_no_source_holds_is_left_out():
    assert provenance("CIS 10000300", [("get_shortage", "{}")]) == []


@pytest.mark.parametrize("figure", ["42%", "$42", "42 items"])
def test_a_figure_that_is_not_an_identifier_has_no_provenance(figure):
    assert provenance(f"About {figure}.", [("get_shortage", '{"n": 42}')]) == []


def test_a_cip13_keeps_its_provenance():
    sources = [("get_shortage", '{"cip13": "3400930000001"}')]
    assert provenance("CIP 3400930000001.", sources) == [{"raw": "3400930000001", "source": "get_shortage"}]
