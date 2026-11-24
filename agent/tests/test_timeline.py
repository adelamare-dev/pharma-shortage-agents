from __future__ import annotations

import asyncio

from timeline import emit, make_step


def test_make_step_carries_its_fields():
    step = make_step("code", "code", "priority", "call-1", priority="HIGH")
    assert step == {
        "lane": "code",
        "kind": "code",
        "tech": "priority",
        "parentToolCallId": "call-1",
        "data": {"priority": "HIGH"},
    }


def test_make_step_defaults_to_no_parent_call():
    step = make_step("supervisor", "model", "ministral-14b-2512")
    assert step["parentToolCallId"] is None
    assert step["data"] == {}


def test_emit_without_a_parent_run_is_logged_not_raised(caplog):
    with caplog.at_level("WARNING", logger="uvicorn.error"):
        asyncio.run(emit(make_step("guard", "guard", "figure_guard", checked=1)))
    assert any("timeline_step" in r.getMessage() for r in caplog.records)
