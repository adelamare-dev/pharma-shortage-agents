from __future__ import annotations

import asyncio
import json
from typing import Annotated, Any, cast

import pytest
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolCallId, tool
from pydantic import BaseModel

import isolated_subagents
import timeline
from isolated_subagents import MAX_STEP_ARGS_CHARS
from tests.fakes import ScriptedToolCaller
from timeline import TIMELINE_EVENT, make_step


@tool
def lookup_stock(status: str | None = None) -> str:
    """Look up stock lines, optionally by status."""
    return json.dumps({"status": status, "lines": 3})


@tool
def lookup_history(months: int = 3, note: str = "") -> str:
    """Look up the history of the last months."""
    return json.dumps({"months": months})


@tool(response_format="content_and_artifact")
async def do_lookup(
    query: str,
    config: RunnableConfig,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> tuple[str, dict]:
    """A subagent tool built on the isolated runner, as the real ones are."""
    result, sources = await isolated_subagents._run_subagent(
        query, "You look things up.", [lookup_stock, lookup_history], config, tool_call_id
    )
    return result, {"sources": sources}


SUBAGENT_SCRIPT = [
    ("lookup_stock", {"status": "low"}),
    ("lookup_history", {"months": 3, "note": "x" * 400}),
]


@pytest.fixture
def parent_events(monkeypatch):
    """Every event of a parent turn in which the orchestrator calls do_lookup."""
    subagent_model = ScriptedToolCaller(script=SUBAGENT_SCRIPT)
    monkeypatch.setattr(
        isolated_subagents, "subagent_chat_model", lambda: subagent_model
    )
    parent_model = ScriptedToolCaller(
        script=[("do_lookup", {"query": "stock and history"})]
    )
    parent = create_agent(model=parent_model, tools=[do_lookup])

    async def collect():
        return [
            e
            async for e in parent.astream_events(
                {"messages": [HumanMessage(content="hi")]}, version="v2"
            )
        ]

    return asyncio.run(collect())


def _steps(events):
    return [
        e for e in events
        if e["event"] == "on_custom_event"
        and e["name"] == TIMELINE_EVENT
        and e["data"]["kind"] == "tool"
    ]


def test_steps_are_emitted_in_order_while_the_tool_runs(parent_events):
    steps = _steps(parent_events)
    assert [s["data"]["tech"] for s in steps] == ["lookup_stock", "lookup_history"]
    assert all(len(s["data"]["data"]["args"]) <= MAX_STEP_ARGS_CHARS for s in steps)
    assert json.loads(steps[0]["data"]["data"]["args"]) == {"status": "low"}

    # Both steps arrive before the tool's own end event.
    names = [(e["event"], e.get("name")) for e in parent_events]
    tool_end = names.index(("on_tool_end", "do_lookup"))
    last_step = max(i for i, e in enumerate(parent_events) if e in steps)
    assert last_step < tool_end


def test_steps_carry_the_id_of_the_call_that_started_them(parent_events):
    # The expected id comes from the parent's own tool result, not from the steps.
    tool_end = next(
        e for e in parent_events
        if e["event"] == "on_tool_end" and e["name"] == "do_lookup"
    )
    call_id = tool_end["data"]["output"].tool_call_id
    assert call_id.startswith("call")
    steps = _steps(parent_events)
    assert steps
    assert {s["data"]["parentToolCallId"] for s in steps} == {call_id}


def test_subagent_tokens_do_not_leak_to_the_parent_stream(parent_events):
    started = [e for e in parent_events if e["event"] == "on_chat_model_start"]
    # The orchestrator calls its model twice; the subagent's three calls stay hidden.
    assert len(started) == 2
    leaked = {"lookup_stock", "lookup_history"}
    assert not leaked & {
        e["name"] for e in parent_events if e["event"].startswith("on_tool_")
    }


def _run_parent(monkeypatch, subagent_model):
    monkeypatch.setattr(
        isolated_subagents, "subagent_chat_model", lambda: subagent_model
    )
    parent = create_agent(
        model=ScriptedToolCaller(script=[("do_lookup", {"query": "q"})]),
        tools=[do_lookup],
    )
    return asyncio.run(parent.ainvoke({"messages": [HumanMessage(content="hi")]}))


def test_a_failing_step_event_does_not_discard_the_result(monkeypatch, caplog):
    baseline = _run_parent(monkeypatch, ScriptedToolCaller(script=SUBAGENT_SCRIPT))

    async def broken_dispatch(*args, **kwargs):
        raise RuntimeError("stream closed")

    monkeypatch.setattr(timeline, "adispatch_custom_event", broken_dispatch)
    with caplog.at_level("WARNING", logger="uvicorn.error"):
        out = _run_parent(monkeypatch, ScriptedToolCaller(script=SUBAGENT_SCRIPT))
    tool_message = next(m for m in out["messages"] if m.type == "tool")
    expected = next(m for m in baseline["messages"] if m.type == "tool")
    assert tool_message.status != "error"
    assert tool_message.content == expected.content
    assert "stream closed" in caplog.text


def test_sends_are_awaited_when_the_subagent_thread_raises(monkeypatch, recwarn):
    delivered = []

    async def slow_dispatch(name, data, config=None):
        await asyncio.sleep(0.05)
        delivered.append(data["tech"])
        raise RuntimeError("late failure")

    def broken_thread(query, system_prompt, agent_tools, on_step, lane, response_format=None):
        on_step(make_step(lane, "tool", "lookup_stock", None, args="{}"))
        raise ValueError("subagent crashed")

    monkeypatch.setattr(timeline, "adispatch_custom_event", slow_dispatch)
    monkeypatch.setattr(isolated_subagents, "_stream_subagent", broken_thread)

    with pytest.raises(ValueError, match="subagent crashed"):
        asyncio.run(
            isolated_subagents._run_subagent("q", "p", [], {}, "call1")
        )
    # The scheduled send ran to the end instead of being abandoned.
    assert delivered == ["lookup_stock"]


def test_the_result_keeps_the_text_and_carries_the_inner_tool_texts(monkeypatch):
    model = ScriptedToolCaller(script=[("lookup_stock", {})])
    monkeypatch.setattr(isolated_subagents, "subagent_chat_model", lambda: model)
    parent = create_agent(
        model=ScriptedToolCaller(script=[("do_lookup", {"query": "q"})]),
        tools=[do_lookup],
    )
    out = asyncio.run(parent.ainvoke({"messages": [HumanMessage(content="hi")]}))
    message = next(m for m in out["messages"] if m.type == "tool")
    # The content is the subagent's closing text (empty: the scripted model ends
    # with ""); the artifact holds what its own tool returned, which is the
    # tool message the subagent's model received on its second call.
    assert message.content == ""
    seen = next(m for m in model.calls[1] if m.type == "tool")
    assert message.artifact == {"sources": [seen.content]}
    assert message.artifact["sources"][0]


def test_the_structured_answer_tool_is_not_reported_as_a_step(monkeypatch):
    class Verdict(BaseModel):
        """A closing answer."""

        text: str

    model = ScriptedToolCaller(
        script=[("lookup_stock", {}), ("Verdict", {"text": "done"})]
    )
    monkeypatch.setattr(isolated_subagents, "subagent_chat_model", lambda: model)
    reported = []
    answer, _ = isolated_subagents._stream_subagent(
        "q", "p", [lookup_stock], reported.append, "substitution", Verdict
    )
    assert json.loads(answer) == {"text": "done"}
    assert [c["tech"] for c in reported] == ["lookup_stock"]


def _timeline_steps(events, kind=None):
    return [
        e["data"] for e in events
        if e["event"] == "on_custom_event"
        and e["name"] == TIMELINE_EVENT
        and (kind is None or e["data"]["kind"] == kind)
    ]


@pytest.fixture
def assess_events(store, monkeypatch):
    """Every event of a parent turn in which the orchestrator calls assess_substitution on CIS 100."""
    subagent_model = ScriptedToolCaller(script=[("get_shortage", {"cis": "100"})])
    monkeypatch.setattr(isolated_subagents, "subagent_chat_model", lambda: subagent_model)
    parent = create_agent(
        model=ScriptedToolCaller(script=[("assess_substitution", {"cis": "100"})]),
        tools=[isolated_subagents.assess_substitution],
    )

    async def collect():
        return [
            e
            async for e in parent.astream_events(
                {"messages": [HumanMessage(content="hi")]}, version="v2"
            )
        ]

    return asyncio.run(collect())


def test_code_steps_precede_the_subagent_steps(assess_events):
    steps = _timeline_steps(assess_events)
    assert [s["tech"] for s in steps[:3]] == ["priority", "find_alternatives", "get_shortage"]
    assert steps[0]["lane"] == "code" and steps[0]["kind"] == "code"
    assert steps[0]["data"] == {"priority": "HIGH"}
    assert steps[1]["data"] == {"available": 1, "total": 1}
    assert steps[0]["parentToolCallId"] == steps[1]["parentToolCallId"] == steps[2]["parentToolCallId"]
    assert steps[0]["parentToolCallId"].startswith("call")


def test_no_code_step_for_an_unknown_cis(store, monkeypatch):
    monkeypatch.setattr(
        isolated_subagents, "subagent_chat_model", lambda: ScriptedToolCaller(script=[])
    )
    parent = create_agent(
        model=ScriptedToolCaller(script=[("assess_substitution", {"cis": "999"})]),
        tools=[isolated_subagents.assess_substitution],
    )

    async def collect():
        return [
            e
            async for e in parent.astream_events(
                {"messages": [HumanMessage(content="hi")]}, version="v2"
            )
        ]

    assert not _timeline_steps(asyncio.run(collect()), "code")


def test_a_store_failure_in_the_code_steps_does_not_stop_the_assessment(monkeypatch, caplog):
    def broken_store():
        raise RuntimeError("snapshot unreadable")

    monkeypatch.setattr(isolated_subagents, "get_store", broken_store)
    monkeypatch.setattr(
        isolated_subagents, "subagent_chat_model", lambda: ScriptedToolCaller(script=[])
    )
    parent = create_agent(
        model=ScriptedToolCaller(script=[("assess_substitution", {"cis": "100"})]),
        tools=[isolated_subagents.assess_substitution],
    )
    with caplog.at_level("WARNING", logger="uvicorn.error"):
        out = asyncio.run(parent.ainvoke({"messages": [HumanMessage(content="hi")]}))
    tool_message = next(m for m in out["messages"] if m.type == "tool")
    assert tool_message.status != "error"
    assert json.loads(tool_message.content) == {"summary": "", "alternative_cis": []}
    assert "snapshot unreadable" in caplog.text


def test_subagent_calls_report_usage(monkeypatch):
    subagent_model = ScriptedToolCaller(
        script=SUBAGENT_SCRIPT,
        usage={"input_tokens": 5, "output_tokens": 2, "total_tokens": 7},
    )
    monkeypatch.setattr(isolated_subagents, "subagent_chat_model", lambda: subagent_model)
    parent = create_agent(
        model=ScriptedToolCaller(script=[("do_lookup", {"query": "q"})]),
        tools=[do_lookup],
    )

    async def collect():
        return [
            e
            async for e in parent.astream_events(
                {"messages": [HumanMessage(content="hi")]}, version="v2"
            )
        ]

    events = asyncio.run(collect())
    tool_end = next(
        e for e in events if e["event"] == "on_tool_end" and e["name"] == "do_lookup"
    )
    call_id = cast(Any, tool_end["data"].get("output")).tool_call_id
    steps: list[dict[str, Any]] = [dict(d) for d in _timeline_steps(events, "model")]
    # One per answer of the subagent: two tool requests and the final reply.
    assert len(steps) == 3
    for step in steps:
        assert step["lane"] == "substitution"
        assert step["tech"] == isolated_subagents.SUBAGENT_MODEL
        assert step["parentToolCallId"] == call_id
        assert step["data"]["input"] == 5 and step["data"]["output"] == 2
        assert step["data"]["costUsd"] == pytest.approx(7 * 0.2 / 1e6)


def test_a_subagent_retry_is_reported_on_a_copy_of_the_client(monkeypatch):
    import deepagents

    import models

    shared: Any = models.subagent_chat_model()
    monkeypatch.setattr(isolated_subagents, "subagent_chat_model", lambda: shared)
    captured = {}

    class FakeAgent:
        def stream(self, *args, **kwargs):
            yield ("values", {"messages": [HumanMessage(content="a")]})

    def fake_create(model, **kwargs):
        captured["model"] = model
        return FakeAgent()

    monkeypatch.setattr(deepagents, "create_deep_agent", fake_create)
    steps = []
    isolated_subagents._stream_subagent("q", "p", [], steps.append, "substitution")

    assert captured["model"] is not shared
    assert shared.on_retry is None
    captured["model"].on_retry(2.0)
    assert steps == [
        make_step("substitution", "retry", models.SUBAGENT_MODEL, None, waitS=2.0)
    ]
