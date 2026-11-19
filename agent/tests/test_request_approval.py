from __future__ import annotations

import json

import pytest

import frontend_tools
from frontend_tools import request_approval

NOTE = "Prefer ALPHA GENERIC 500 mg (CIS 200) while CIS 100 is short."


@pytest.fixture
def interrupt_spy(monkeypatch):
    """Stand in for copilotkit_interrupt: records the card and answers with `.answer`."""

    class Spy:
        calls: list = []
        answer: object = {"approved": True, "effectIds": ["prescriber_note"]}

    spy = Spy()
    spy.calls = []

    def fake(message=None, action=None, args: dict | None = None):
        spy.calls.append({"action": action, "args": args})
        return json.dumps(spy.answer), spy.answer

    monkeypatch.setattr(frontend_tools, "copilotkit_interrupt", fake)
    return spy


def call(thread="thread-1", call_id="call-1", **overrides):
    """The tool's result, decoded: it is always a JSON object."""
    args = {"cis": "100", "note": NOTE, "alternative_cis": ["200"], **overrides}
    tool_call = {"name": "request_approval", "args": args, "id": call_id, "type": "tool_call"}
    message = request_approval.invoke(tool_call, config={"configurable": {"thread_id": thread}})
    return json.loads(message.content)


def test_foreign_alternative_is_refused_without_interrupt(store, interrupt_spy):
    receipt = call(alternative_cis=["200", "300"])
    assert receipt["outcome"] == "refused"
    assert receipt["cis"] == "100"
    assert receipt["reason"] == "not a same-substance alternative: 300"
    assert receipt["message"]
    assert receipt["approved"] == [] and receipt["declined"] == []
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_the_card_carries_code_values_and_the_note(store, interrupt_spy):
    call()
    (sent,) = interrupt_spy.calls
    assert sent["action"] == "request_approval"
    assert sent["args"] == {
        "cis": "100",
        "product": "ALPHA 500 mg",
        "priority": "HIGH",
        "effects": [
            {
                "id": "prescriber_note",
                "type": "prescriber_note",
                "label": "Prescriber note",
                "checked": True,
                "detail": {
                    "note": NOTE,
                    "sources": [{"cis": "100", "ansmUrl": "https://ansm.example/100"}],
                },
            }
        ],
    }


def test_the_model_passes_only_the_plan_arguments():
    assert set(request_approval.args) == {"cis", "note", "alternative_cis"}


def test_subset_of_effects_is_accepted(store, interrupt_spy):
    receipt = call()
    assert receipt["outcome"] == "approved"
    assert receipt["approved"] == ["prescriber_note"]
    assert receipt["declined"] == []
    assert [n["cis"] for n in store.notes()] == ["100"]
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


# CIS 300 has no same-substance alternative in the test snapshots.
MODEL_NOTE = "Ask the prescriber about the therapeutic options."


def test_no_alternative_note_starts_with_fixed_text(store, interrupt_spy):
    call(cis="300", note=MODEL_NOTE, alternative_cis=[])
    (sent,) = interrupt_spy.calls
    note = sent["args"]["effects"][0]["detail"]["note"]
    assert note == f"{frontend_tools.NO_ALTERNATIVE_TEXT} {MODEL_NOTE}"
    call(cis="300", note=frontend_tools.NO_ALTERNATIVE_TEXT, alternative_cis=[], call_id="call-2")
    assert interrupt_spy.calls[1]["args"]["effects"][0]["detail"]["note"] == frontend_tools.NO_ALTERNATIVE_TEXT


def test_no_alternative_payload_flags_escalation(store, interrupt_spy):
    call(cis="300", note=MODEL_NOTE, alternative_cis=[])
    assert interrupt_spy.calls[0]["args"]["escalation"] is True
    receipt = call(call_id="call-2")
    assert receipt["outcome"] == "approved"
    assert "escalation" not in interrupt_spy.calls[1]["args"]


def test_no_alternative_stores_the_escalation_note(store, interrupt_spy):
    receipt = call(cis="300", note=MODEL_NOTE, alternative_cis=[])
    assert receipt["outcome"] == "approved"
    assert store.notes()[0]["note"].startswith(frontend_tools.NO_ALTERNATIVE_TEXT)


def test_no_alternative_refuses_any_named_alternative(store, interrupt_spy):
    receipt = call(cis="300", alternative_cis=["200"])
    assert receipt["outcome"] == "refused"
    assert interrupt_spy.calls == []


FILLED_SENTENCE = "Same-substance alternatives in the BDPM: ALPHA GENERIC 500 mg (CIS 200, available)."


def test_empty_alternatives_are_filled_in_from_the_store(store, interrupt_spy):
    call(alternative_cis=[])
    note = interrupt_spy.calls[0]["args"]["effects"][0]["detail"]["note"]
    assert note == f"{NOTE} {FILLED_SENTENCE}"
    assert "escalation" not in interrupt_spy.calls[0]["args"]
    assert store.notes()[0]["alternativeCis"] == ["200"]
    assert store.notes()[0]["note"] == note


def test_named_alternatives_are_left_untouched(store, interrupt_spy):
    call(alternative_cis=["200"])
    assert interrupt_spy.calls[0]["args"]["effects"][0]["detail"]["note"] == NOTE
    assert store.notes()[0]["alternativeCis"] == ["200"]


def test_unknown_shortage_is_refused_without_interrupt(store, interrupt_spy):
    receipt = call(cis="999", alternative_cis=[])
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == "unknown shortage: 999"
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_a_foreign_cis_in_the_note_is_refused_without_interrupt(store, interrupt_spy):
    receipt = call(note="Prefer CIS 99999999 instead.")
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == "not a same-substance alternative: 99999999"
    assert receipt["message"]
    assert interrupt_spy.calls == []
    assert store.notes() == []


def test_a_foreign_cis_inside_an_unverified_mark_is_refused(store, interrupt_spy):
    receipt = call(note="Prefer CIS ⟦unverified:99999999⟧ instead.")
    assert receipt["outcome"] == "refused"
    assert receipt["reason"] == "not a same-substance alternative: 99999999"
    assert interrupt_spy.calls == []
