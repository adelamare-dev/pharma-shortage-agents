from __future__ import annotations

import asyncio

import timeline
from timeline import emit, make_step, spawn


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


def test_spawn_without_a_loop_is_logged_not_raised(caplog):
    with caplog.at_level("WARNING", logger="uvicorn.error"):
        spawn(make_step("supervisor", "retry", "m", None, waitS=1.0))
    assert any("timeline_step" in r.getMessage() for r in caplog.records)


def test_spawn_inside_a_running_loop_emits_the_step(monkeypatch):
    seen = []

    async def fake_emit(step, config=None):
        seen.append(step)

    monkeypatch.setattr(timeline, "emit", fake_emit)
    step = make_step("supervisor", "retry", "m", None, waitS=1.0)

    async def body():
        spawn(step)
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    asyncio.run(body())
    assert seen == [step]
