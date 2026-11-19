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
