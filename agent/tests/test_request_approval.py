from __future__ import annotations

import json

import pytest

import frontend_tools
from frontend_tools import request_approval


@pytest.fixture
def interrupt_spy(monkeypatch):
    """Stand in for copilotkit_interrupt: records the card and answers with `.answer`."""

    class Spy:
        calls: list = []
        answer: object = {"approved": True}

    spy = Spy()
    spy.calls = []

    def fake(message=None, action=None, args: dict | None = None):
        spy.calls.append({"action": action, "args": args})
        return json.dumps(spy.answer), spy.answer

    monkeypatch.setattr(frontend_tools, "copilotkit_interrupt", fake)
    return spy


def call(**args):
    """The tool's result, decoded: it is always a JSON object."""
    return json.loads(request_approval.invoke(args))


def test_the_card_carries_only_the_action_the_model_named(interrupt_spy):
    call(action="Do the thing")
    (sent,) = interrupt_spy.calls
    assert sent == {"action": "request_approval", "args": {"action": "Do the thing"}}


def test_the_model_passes_nothing_but_the_action():
    assert set(request_approval.args) == {"action"}


def test_approval_is_reported(interrupt_spy):
    assert call(action="x")["outcome"] == "approved"


@pytest.mark.parametrize(
    "answer",
    [{"approved": False}, {"approved": "yes"}, {"message": "ok"}, "not json", "[]", None],
)
def test_anything_but_a_clear_approval_is_a_rejection(interrupt_spy, answer):
    interrupt_spy.answer = answer
    assert call(action="x")["outcome"] == "rejected"
