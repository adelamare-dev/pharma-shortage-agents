from __future__ import annotations

import json

import pytest
from langgraph.errors import GraphInterrupt
from pydantic import ValidationError

import frontend_tools
from frontend_tools import request_approval

# Eight-digit CIS, as the BDPM writes them: the tool refuses any other shape.
SHORT = "10000100"
GENERIC = "10000200"
NO_ALT = "10000300"
UNKNOWN = "99999999"
NOTE = f"Prefer ALPHA GENERIC 500 mg (CIS {GENERIC}) while CIS {SHORT} is short."


@pytest.fixture
def store(tmp_path, monkeypatch):
    """The shared two-snapshot store, with every CIS rewritten to eight digits."""
    import shortage_store
    from tests import test_shortage_api as api

    ids = {"100": SHORT, "200": GENERIC, "300": NO_ALT}

    def widen(cis: str) -> str:
        return ids.get(cis, cis.ljust(8, "0"))

    def widen_dispo(rows):
        return [(widen(row[0]), *row[1:]) for row in rows]

    monkeypatch.setattr(api, "SPECIALTIES", {widen(k): v for k, v in api.SPECIALTIES.items()})
    monkeypatch.setattr(api, "SUBSTANCES", {widen(k): v for k, v in api.SUBSTANCES.items()})
    monkeypatch.setattr(api, "MITM_CIS", SHORT)
    api.write_snapshot(tmp_path, "2026-11-03", "2026-10-30", widen_dispo(api.OLD_DISPO))
    api.write_snapshot(tmp_path, "2026-11-17", "2026-11-03", widen_dispo(api.NEW_DISPO))
    store = shortage_store.ShortageStore(tmp_path)
    monkeypatch.setattr(shortage_store, "_store", store)
    return store


@pytest.fixture
def interrupt_spy(monkeypatch):
    """Stand in for langgraph's interrupt: records the value and answers with `.answer`."""

    class Spy:
        calls: list = []
        answer: object = {"approved": True, "effectIds": ["prescriber_note"]}

    spy = Spy()
    spy.calls = []

    def fake(value: dict) -> object:
        spy.calls.append(value)
        return spy.answer

    monkeypatch.setattr(frontend_tools, "interrupt", fake)
    return spy


def call(thread="thread-1", call_id="call-1", **overrides):
    """The tool's result, decoded: it is always a JSON object."""
    args = {"cis": SHORT, "note": NOTE, "alternative_cis": [GENERIC], **overrides}
    tool_call = {"name": "request_approval", "args": args, "id": call_id, "type": "tool_call"}
    message = request_approval.invoke(tool_call, config={"configurable": {"thread_id": thread}})
    return json.loads(message.content)


def test_foreign_alternative_is_refused_without_interrupt(store, interrupt_spy):
    receipt = call(alternative_cis=[GENERIC, "30000000"])
    assert receipt["outcome"] == "refused"
    assert receipt["cis"] == SHORT
    assert receipt["reason"] == "not a same-substance alternative: 30000000"
    assert receipt["message"]
    assert receipt["approved"] == [] and receipt["declined"] == []
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_the_card_carries_code_values_and_the_note(store, interrupt_spy):
    call()
    (sent,) = interrupt_spy.calls
    assert sent["plan"] == {
        "cis": SHORT,
        "product": "ALPHA 500 mg",
        "priority": "HIGH",
        "sourceDate": "2026-11-03",
        "effects": [
            {
                "id": "prescriber_note",
                "type": "prescriber_note",
                "label": "Prescriber note",
                "checked": True,
                "detail": {
                    "note": NOTE,
                    "sources": [{"cis": SHORT, "ansmUrl": f"https://ansm.example/{SHORT}"}],
                    "provenance": [
                        {"raw": GENERIC, "source": "list_alternatives"},
                        {"raw": SHORT, "source": "get_shortage"},
                    ],
                },
            }
        ],
    }


def test_the_interrupt_value_names_the_action_and_the_tool_call(store, interrupt_spy):
    call()
    (sent,) = interrupt_spy.calls
    assert sent["reason"] == "request_approval"
    assert sent["toolCallId"] == "call-1"
    assert {"cis", "product", "priority", "effects"} <= set(sent["plan"])


def test_the_model_passes_only_the_plan_arguments():
    assert set(request_approval.args) == {"cis", "note", "alternative_cis"}


def test_subset_of_effects_is_accepted(store, interrupt_spy):
    receipt = call()
    assert receipt["outcome"] == "approved"
    assert receipt["approved"] == ["prescriber_note"]
    assert receipt["declined"] == []
    assert [n["cis"] for n in store.notes()] == [SHORT]
    assert store.notes()[0]["note"] == NOTE


@pytest.mark.parametrize(
    "answer",
    [
        {"approved": True, "effectIds": []},
        {"approved": False, "effectIds": ["prescriber_note"]},
        {"approved": True, "effectIds": ["prescriber_note", "never_shown"]},
        {"approved": True, "effectIds": ["prescriber_note", "prescriber_note"]},
        {"approved": True, "effectIds": [{"x": 1}]},
        {"approved": True, "effectIds": "prescriber_note"},
        {"approved": True},
        {"approved": "yes", "effectIds": ["prescriber_note"]},
        "not json",
        "[]",
        None,
    ],
)
def test_declined_or_malformed_answer_is_rejected_and_changes_nothing(store, interrupt_spy, answer):
    interrupt_spy.answer = answer
    receipt = call()
    assert receipt["outcome"] == "rejected"
    assert receipt["approved"] == []
    assert receipt["declined"] == ["prescriber_note"]
    assert store.notes() == []


MALFORMED_MESSAGE = "The answer could not be applied. Nothing was changed."
LONG_ID = "x" * 60


@pytest.mark.parametrize(
    ("answer", "message", "reason"),
    [
        ({"approved": False, "effectIds": ["prescriber_note"]}, "Rejected by the user. Nothing was changed.", None),
        ({"approved": False}, "Rejected by the user. Nothing was changed.", None),
        ({"effectIds": ["prescriber_note"]}, MALFORMED_MESSAGE, "malformed answer: approved is not a boolean"),
        ({"approved": "yes", "effectIds": ["prescriber_note"]}, MALFORMED_MESSAGE, "malformed answer: approved is not a boolean"),
        ("not json", MALFORMED_MESSAGE, "malformed answer: approved is not a boolean"),
        ({"approved": True}, MALFORMED_MESSAGE, "malformed answer: effectIds is not a list"),
        ({"approved": True, "effectIds": "prescriber_note"}, MALFORMED_MESSAGE, "malformed answer: effectIds is not a list"),
        ({"approved": True, "effectIds": [42]}, MALFORMED_MESSAGE, "malformed answer: effect id is not a string: 42"),
        ({"approved": True, "effectIds": [{"x": 1}]}, MALFORMED_MESSAGE, 'malformed answer: effect id is not a string: {"x": 1}'),
        ({"approved": True, "effectIds": ["watchlist"]}, MALFORMED_MESSAGE, 'malformed answer: unknown effect: "watchlist"'),
        (
            {"approved": True, "effectIds": [LONG_ID]},
            MALFORMED_MESSAGE,
            "malformed answer: unknown effect: " + json.dumps(LONG_ID)[:40],
        ),
        (
            {"approved": True, "effectIds": ["prescriber_note", "prescriber_note"]},
            MALFORMED_MESSAGE,
            'malformed answer: repeated effect: "prescriber_note"',
        ),
        ({"approved": True, "effectIds": []}, MALFORMED_MESSAGE, "no effect was selected"),
    ],
)
def test_rejected_receipt_says_why_unless_the_user_rejected(store, interrupt_spy, answer, message, reason):
    interrupt_spy.answer = answer
    receipt = call()
    assert receipt["outcome"] == "rejected"
    assert receipt["message"] == message
    assert receipt.get("reason") == reason
    assert receipt["approved"] == []
    assert receipt["declined"] == ["prescriber_note"]
    assert store.notes() == []


def test_replayed_resume_applies_once(store, interrupt_spy):
    first = call()
    again = call()
    assert first == again
    assert len(store.notes()) == 1
    # Another tool call of the same thread is a new decision.
    call(call_id="call-2")
    assert len(store.notes()) == 2


def test_receipt_lists_approved_and_declined(store, interrupt_spy):
    approved = call()
    assert (approved["approved"], approved["declined"]) == (["prescriber_note"], [])
    interrupt_spy.answer = {"approved": False, "effectIds": []}
    rejected = call(call_id="call-2")
    assert (rejected["approved"], rejected["declined"]) == ([], ["prescriber_note"])


def test_reset_clears_notes_and_applied_keys(store, interrupt_spy):
    call()
    store.reset()
    assert store.notes() == []
    call()
    assert len(store.notes()) == 1


# NO_ALT has no same-substance alternative in the test snapshots.
MODEL_NOTE = "Ask the prescriber about the therapeutic options."


def test_no_alternative_note_starts_with_fixed_text(store, interrupt_spy):
    call(cis=NO_ALT, note=MODEL_NOTE, alternative_cis=[])
    (sent,) = interrupt_spy.calls
    note = sent["plan"]["effects"][0]["detail"]["note"]
    assert note == f"{frontend_tools.NO_ALTERNATIVE_TEXT} {MODEL_NOTE}"
    call(cis=NO_ALT, note=frontend_tools.NO_ALTERNATIVE_TEXT, alternative_cis=[], call_id="call-2")
    assert interrupt_spy.calls[1]["plan"]["effects"][0]["detail"]["note"] == frontend_tools.NO_ALTERNATIVE_TEXT


def test_no_alternative_payload_flags_escalation(store, interrupt_spy):
    call(cis=NO_ALT, note=MODEL_NOTE, alternative_cis=[])
    assert interrupt_spy.calls[0]["plan"]["escalation"] is True
    receipt = call(call_id="call-2")
    assert receipt["outcome"] == "approved"
    assert "escalation" not in interrupt_spy.calls[1]["plan"]


def test_no_alternative_stores_the_escalation_note(store, interrupt_spy):
    receipt = call(cis=NO_ALT, note=MODEL_NOTE, alternative_cis=[])
    assert receipt["outcome"] == "approved"
    assert store.notes()[0]["note"].startswith(frontend_tools.NO_ALTERNATIVE_TEXT)


def test_no_alternative_refuses_any_named_alternative(store, interrupt_spy):
    receipt = call(cis=NO_ALT, alternative_cis=[GENERIC])
    assert receipt["outcome"] == "refused"
    assert interrupt_spy.calls == []


FILLED_SENTENCE = f"Same-substance alternatives in the BDPM: ALPHA GENERIC 500 mg (CIS {GENERIC}, available)."


def test_empty_alternatives_are_filled_in_from_the_store(store, interrupt_spy):
    call(alternative_cis=[])
    note = interrupt_spy.calls[0]["plan"]["effects"][0]["detail"]["note"]
    assert note == f"{NOTE} {FILLED_SENTENCE}"
    assert "escalation" not in interrupt_spy.calls[0]["plan"]
    assert store.notes()[0]["alternativeCis"] == [GENERIC]
    assert store.notes()[0]["note"] == note


def test_named_alternatives_are_left_untouched(store, interrupt_spy):
    call(alternative_cis=[GENERIC])
    assert interrupt_spy.calls[0]["plan"]["effects"][0]["detail"]["note"] == NOTE
    assert store.notes()[0]["alternativeCis"] == [GENERIC]


def test_unknown_shortage_is_refused_without_interrupt(store, interrupt_spy):
    receipt = call(cis=UNKNOWN, alternative_cis=[])
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == f'unknown shortage: "{UNKNOWN}"'
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_a_foreign_cis_in_the_note_is_refused_without_interrupt(store, interrupt_spy):
    receipt = call(note=f"Prefer CIS {UNKNOWN} instead.")
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == f"not a same-substance alternative: {UNKNOWN}"
    assert receipt["message"]
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_a_foreign_cis_inside_an_unverified_mark_is_refused(store, interrupt_spy):
    receipt = call(note=f"Prefer CIS ⟦unverified:{UNKNOWN}⟧ instead.")
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == f"not a same-substance alternative: {UNKNOWN}"
    assert interrupt_spy.calls == []


@pytest.mark.parametrize("form", ["CIS{}", "CIS_{}", "x{}", "{}a"])
def test_a_foreign_cis_glued_to_text_is_refused_without_interrupt(store, interrupt_spy, form):
    receipt = call(note=f"Prefer {form.format(UNKNOWN)} instead.")
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == f"not a same-substance alternative: {UNKNOWN}"
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_a_cis_followed_by_a_dash_and_digit_is_refused(store, interrupt_spy):
    receipt = call(note="Use lot 12345678-9.")
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == "not a same-substance alternative: 12345678"
    assert interrupt_spy.calls == []


def test_a_foreign_cis_in_fullwidth_digits_is_refused(store, interrupt_spy):
    assert call(note="Prefer CIS １２３４５６７８ instead.")["outcome"] == "refused"
    assert interrupt_spy.calls == []


@pytest.mark.parametrize("token", [f"CIS{GENERIC}", "CIP13_3400930000001"])
def test_a_real_glued_cis_or_a_cip13_is_not_a_foreign_cis(store, interrupt_spy, token):
    assert call(note=f"Prefer {token}.")["outcome"] == "approved"


@pytest.mark.parametrize("cis", ["6565240", "65652406x", "A" * 500, "", "10000100 ", "٦٥٦٥٢٤٠٦"])
def test_malformed_cis_is_refused_without_interrupt(store, interrupt_spy, monkeypatch, cis):
    lookups: list[str] = []
    real_shortage = store.shortage

    def recording_shortage(value):
        lookups.append(value)
        return real_shortage(value)

    monkeypatch.setattr(store, "shortage", recording_shortage)
    receipt = call(cis=cis, alternative_cis=[])
    assert receipt["outcome"] == "refused"
    assert receipt["reason"].startswith("unknown shortage:")
    assert lookups == []
    assert len(receipt["reason"]) <= len("unknown shortage: ") + frontend_tools.MAX_ECHO_CHARS
    assert len(receipt["cis"]) <= frontend_tools.MAX_ECHO_CHARS
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_note_at_limit_is_accepted(store, interrupt_spy):
    receipt = call(note="n" * frontend_tools.MAX_NOTE_CHARS, alternative_cis=[GENERIC])
    assert receipt["outcome"] == "approved"
    assert len(interrupt_spy.calls) == 1


def test_note_over_limit_is_refused_without_interrupt(store, interrupt_spy):
    receipt = call(note="n" * (frontend_tools.MAX_NOTE_CHARS + 1))
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == "note too long: 2001 characters (max 2000)"
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_an_empty_thread_id_is_refused_without_interrupt(store, interrupt_spy):
    receipt = call(thread="")
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == "missing thread id"
    assert receipt["cis"] == SHORT
    assert receipt["message"] == "The conversation could not be identified. Nothing was changed."
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_an_answer_after_a_reset_applies_once(store, interrupt_spy, monkeypatch):
    # First pass: the card is shown and the graph parks on the interrupt.
    def park(value):
        raise GraphInterrupt()

    monkeypatch.setattr(frontend_tools, "interrupt", park)
    with pytest.raises(GraphInterrupt):
        call()
    store.reset()
    # Resume: the same call id, now with the pharmacist's answer.
    monkeypatch.setattr(frontend_tools, "interrupt", lambda value: interrupt_spy.answer)
    assert call()["outcome"] == "approved"
    assert len(store.notes()) == 1
    assert call()["outcome"] == "approved"
    assert len(store.notes()) == 1


def test_a_non_string_note_is_rejected_by_the_tool_schema_without_interrupt(store, interrupt_spy):
    # The tool's argument schema refuses it before the body runs.
    with pytest.raises(ValidationError, match="note"):
        call(note=123)
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_the_plan_carries_the_note_provenance(store, interrupt_spy):
    call()
    plan = interrupt_spy.calls[0]["plan"]
    assert {"raw": GENERIC, "source": "list_alternatives"} in plan["effects"][0]["detail"]["provenance"]


def test_the_plan_is_dated_with_the_bdpm_publication_date(store, interrupt_spy):
    call()
    plan = interrupt_spy.calls[0]["plan"]
    # The active snapshot was collected on 2026-11-17 from a BDPM published on 2026-11-03.
    assert plan["sourceDate"] == "2026-11-03"
    assert plan["sourceDate"] != "2026-11-17"
    assert "snapshotDate" not in plan


def test_the_plan_falls_back_to_the_snapshot_date_without_a_publication_date(
    store, interrupt_spy, tmp_path
):
    manifest = tmp_path / "2026-11-17" / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["sourceUpdated"] = None
    manifest.write_text(json.dumps(data), encoding="utf-8")
    store.reset()
    call()
    assert interrupt_spy.calls[0]["plan"]["sourceDate"] == "2026-11-17"
