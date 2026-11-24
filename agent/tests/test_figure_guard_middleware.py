from __future__ import annotations

import asyncio

from langchain.agents import create_agent
from langchain.agents.middleware import AgentState
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool

from figure_guard_middleware import FigureGuardMiddleware
from tests.fakes import ScriptedReplies

SNAPSHOT = {"totals": {"budget": 1092000}}


@tool
def get_budget() -> str:
    """Return the budget balance."""
    return '{"budget": 1092000}'


@tool
def request_approval(note: str) -> str:
    """Ask the pharmacist to approve."""
    return "approved"


def run(replies: list[AIMessage], question: str = "What is my budget?", snapshot=SNAPSHOT):
    model = ScriptedReplies(replies=replies)
    agent = create_agent(
        model,
        tools=[get_budget, request_approval],
        middleware=[FigureGuardMiddleware(snapshot=lambda: snapshot)],
    )
    result = asyncio.run(agent.ainvoke({"messages": [HumanMessage(question)]}))
    return model, result["messages"]


def test_wrong_then_right_is_retried_once():
    model, messages = run([AIMessage("Budget is $43,000."), AIMessage("Budget is $1,092,000.")])
    assert messages[-1].content == "Budget is $1,092,000."
    assert len(model.calls) == 2
    # The retry saw the wrong reply, then the correction, in that order.
    seen = model.calls[1]
    assert [type(m).__name__ for m in seen] == ["HumanMessage", "AIMessage", "HumanMessage"]
    assert seen[1].content == "Budget is $43,000."
    assert "$43,000" in seen[2].content
    # Neither is left in the final state.
    assert all("$43,000" not in str(m.content) for m in messages)


def test_correction_is_not_left_in_the_thread():
    _, messages = run([AIMessage("Budget is $43,000."), AIMessage("Budget is $1,092,000.")])
    assert [type(m).__name__ for m in messages] == ["HumanMessage", "AIMessage"]


def test_wrong_twice_is_marked():
    model, messages = run([AIMessage("Budget is $43,000."), AIMessage("Budget is $43,000.")])
    assert messages[-1].content == "Budget is ⟦unverified:$43,000⟧."
    assert len(model.calls) == 2
    assert [type(m).__name__ for m in messages] == ["HumanMessage", "AIMessage"]


def test_text_before_a_tool_call_is_checked():
    wrong = AIMessage(
        "Checking $43,000.", tool_calls=[{"id": "call1", "name": "get_budget", "args": {}}]
    )
    right = AIMessage(
        "Checking.", tool_calls=[{"id": "call2", "name": "get_budget", "args": {}}]
    )
    model, messages = run([wrong, right, AIMessage("Budget is $1,092,000.")])
    assert len(model.calls) == 3
    # The retry thread keeps the wrong text but not its tool call, so no call
    # is left without an answer.
    retry_thread = model.calls[1]
    assert [type(m).__name__ for m in retry_thread] == ["HumanMessage", "AIMessage", "HumanMessage"]
    assert retry_thread[1].tool_calls == []
    assert messages[-1].content == "Budget is $1,092,000."
    assert not any("$43,000" in str(m.content) for m in messages)
    # The tool ran once, for the accepted call only.
    assert [m.tool_call_id for m in messages if isinstance(m, ToolMessage)] == ["call2"]


def test_text_before_a_tool_call_is_marked_after_two_failures():
    wrong = AIMessage(
        "Checking $43,000.", tool_calls=[{"id": "call1", "name": "get_budget", "args": {}}]
    )
    model, messages = run([wrong, wrong, AIMessage("Done.")])
    assert len(model.calls) == 3
    marked = [m for m in messages if isinstance(m, AIMessage) and m.tool_calls]
    assert marked[0].content == "Checking ⟦unverified:$43,000⟧."
    assert sum("Checking" in str(m.content) for m in messages) == 1
    assert any(isinstance(m, ToolMessage) for m in messages)


def test_correct_text_passes_untouched():
    model, messages = run([AIMessage("Budget is $1,092,000.")])
    assert len(model.calls) == 1
    assert messages[-1].content == "Budget is $1,092,000."


def test_tool_result_of_the_turn_backs_a_figure():
    call = AIMessage("", tool_calls=[{"id": "call1", "name": "get_budget", "args": {}}])
    model, messages = run([call, AIMessage("Budget is $1,092,000.")], snapshot={})
    assert len(model.calls) == 2
    assert messages[-1].content == "Budget is $1,092,000."


def test_the_correction_names_the_tool_value_a_round_amount_comes_from():
    call = AIMessage("", tool_calls=[{"id": "call1", "name": "get_budget", "args": {}}])
    model, _ = run(
        [call, AIMessage("Budget is $1,090,000."), AIMessage("Budget is $1,092,000.")], snapshot={}
    )
    correction = model.calls[2][-1].content
    assert "The tools returned $1,092,000 where you wrote $1,090,000." in correction


def test_the_correction_gives_no_hint_from_a_snapshot_only_value():
    model, _ = run([AIMessage("Budget is $1,090,000."), AIMessage("Budget is $1,092,000.")])
    assert "The tools returned" not in model.calls[1][-1].content


def test_a_figure_typed_by_the_user_is_admitted():
    model, messages = run([AIMessage("At 12% growth it rises.")], "What if growth is 12%?")
    assert len(model.calls) == 1
    assert messages[-1].content == "At 12% growth it rises."


def test_the_retry_budget_resets_on_a_new_question():
    model = ScriptedReplies(
        replies=[
            AIMessage("Budget is $43,000."),
            AIMessage("Budget is $1,092,000."),
            AIMessage("Budget is $43,000."),
            AIMessage("Budget is $1,092,000."),
        ]
    )
    agent = create_agent(
        model, tools=[get_budget], middleware=[FigureGuardMiddleware(snapshot=lambda: SNAPSHOT)]
    )
    first = asyncio.run(agent.ainvoke({"messages": [HumanMessage("Budget?")]}))
    second = asyncio.run(
        agent.ainvoke({"messages": [*first["messages"], HumanMessage("And now?")]})
    )
    assert second["messages"][-1].content == "Budget is $1,092,000."
    assert len(model.calls) == 4


def run_subagent(final_text: str, sources: list[str]):
    @tool(response_format="content_and_artifact")
    def lookup_history() -> tuple[str, dict]:
        """Subagent stand-in."""
        return final_text, {"sources": sources}

    replies = [
        AIMessage("", tool_calls=[{"id": "s1", "name": "lookup_history", "args": {}}]),
        AIMessage("Your budget grows by 50% over the next year."),
    ]
    model = ScriptedReplies(replies=replies)
    agent = create_agent(
        model,
        tools=[lookup_history],
        middleware=[FigureGuardMiddleware(snapshot=lambda: {})],
    )
    result = asyncio.run(agent.ainvoke({"messages": [HumanMessage("Outlook?")]}))
    return model, result["messages"]


def test_a_figure_only_the_subagent_prose_holds_is_retried_then_marked():
    model, messages = run_subagent("Growth is 50% next year.", ['{"growth_pct": 49.15}'])
    assert "exactly as a tool returned it" in model.calls[-1][-1].content
    assert "⟦unverified:50%⟧" in messages[-1].content


def test_a_figure_in_an_inner_tool_text_is_admitted():
    model, messages = run_subagent("Growth is about half.", ['{"growth_pct": 50}'])
    assert len(model.calls) == 2
    assert messages[-1].content == "Your budget grows by 50% over the next year."


def test_a_tool_message_without_an_artifact_keeps_its_content_as_a_source():
    model = ScriptedReplies(
        replies=[
            AIMessage("", tool_calls=[{"id": "c1", "name": "get_budget", "args": {}}]),
            AIMessage("Budget is $1,092,000."),
        ]
    )
    agent = create_agent(
        model, tools=[get_budget], middleware=[FigureGuardMiddleware(snapshot=lambda: {})]
    )
    result = asyncio.run(agent.ainvoke({"messages": [HumanMessage("Budget?")]}))
    assert result["messages"][-1].content == "Budget is $1,092,000."
    assert len(model.calls) == 2


def test_the_message_kept_for_the_retry_has_no_tool_call_anywhere():
    from langchain_mistralai.chat_models import _convert_message_to_mistral_chat_message as convert

    raw = [{"id": "c1", "index": 0, "function": {"name": "lookup_stock", "arguments": "{}"}}]
    ai = AIMessage(
        "Spend is $43,000.",
        id="a1",
        tool_calls=[{"id": "c1", "name": "lookup_stock", "args": {}}],
        additional_kwargs={"tool_calls": raw, "other": "kept"},
    )
    state: AgentState = {"messages": [HumanMessage("spend?", id="h"), ai]}
    out, check = FigureGuardMiddleware(snapshot=lambda: {})._verdict(state)
    assert out is not None
    assert check is not None and check.outcome == "retry"
    kept = out["messages"][0]
    assert kept.tool_calls == []
    assert "tool_calls" not in kept.additional_kwargs
    assert kept.additional_kwargs["other"] == "kept"
    # The payload built from the retry thread holds no call without a response.
    assert "tool_calls" not in convert(kept)


def _approval(note: str, call_id: str = "call1", text: str = "") -> AIMessage:
    import json

    return AIMessage(
        text,
        tool_calls=[{"id": call_id, "name": "request_approval", "args": {"note": note}}],
        additional_kwargs={
            "tool_calls": [
                {
                    "id": call_id,
                    "type": "function",
                    "function": {"name": "request_approval", "arguments": json.dumps({"note": note})},
                }
            ]
        },
    )


def test_note_with_unknown_cis_triggers_one_correction():
    model, messages = run(
        [_approval("Switch to CIS 69999999."), _approval("Switch with care.", "call2"), AIMessage("Done.")]
    )
    assert len(model.calls) == 3
    retry_thread = model.calls[1]
    assert [type(m).__name__ for m in retry_thread] == ["HumanMessage", "AIMessage", "HumanMessage"]
    assert retry_thread[1].tool_calls == []
    assert "tool_calls" not in retry_thread[1].additional_kwargs
    assert "69999999" in retry_thread[2].content
    assert [m.tool_call_id for m in messages if isinstance(m, ToolMessage)] == ["call2"]
    assert not any("69999999" in str(m.content) for m in messages)


def test_note_marked_after_second_failure_keeps_tool_call():
    import json

    model, messages = run(
        [_approval("Switch to CIS 69999999."), _approval("Switch to CIS 69999999."), AIMessage("Done.")]
    )
    assert len(model.calls) == 3
    kept = [m for m in messages if isinstance(m, AIMessage) and m.tool_calls]
    assert len(kept) == 1
    assert kept[0].tool_calls[0]["name"] == "request_approval"
    assert kept[0].tool_calls[0]["args"]["note"] == "Switch to CIS ⟦unverified:69999999⟧."
    streamed = json.loads(kept[0].additional_kwargs["tool_calls"][0]["function"]["arguments"])
    assert streamed == kept[0].tool_calls[0]["args"]
    assert any(isinstance(m, ToolMessage) for m in messages)


def test_valid_text_with_a_failing_note_retries_once_then_marks_the_note():
    import json

    text = "Submitting the plan for approval."
    model, messages = run(
        [
            _approval("Switch to CIS 69999999.", text=text),
            _approval("Switch to CIS 69999999.", "call2", text=text),
            AIMessage("Done."),
        ]
    )
    assert len(model.calls) == 3
    kept = [m for m in messages if isinstance(m, AIMessage) and m.tool_calls]
    assert len(kept) == 1
    assert kept[0].content == text
    assert kept[0].tool_calls[0]["args"]["note"] == "Switch to CIS ⟦unverified:69999999⟧."
    streamed = json.loads(kept[0].additional_kwargs["tool_calls"][0]["function"]["arguments"])
    assert streamed == kept[0].tool_calls[0]["args"]
    assert any(isinstance(m, ToolMessage) for m in messages)


def test_note_with_a_cis_the_user_typed_passes():
    model, _ = run([_approval("Switch to CIS 60234100."), AIMessage("Done.")], question="Look at CIS 60234100")
    assert len(model.calls) == 2


def guard_steps(replies: list[AIMessage], question: str = "What is my budget?") -> list[dict]:
    agent = create_agent(
        ScriptedReplies(replies=replies),
        tools=[get_budget, request_approval],
        middleware=[FigureGuardMiddleware(snapshot=lambda: SNAPSHOT)],
    )

    async def collect():
        return [
            e
            async for e in agent.astream_events(
                {"messages": [HumanMessage(question)]}, version="v2"
            )
        ]

    return _guard_data(asyncio.run(collect()))


def _guard_data(events) -> list[dict]:
    from timeline import TIMELINE_EVENT

    return [
        e["data"]["data"]
        for e in events
        if e["event"] == "on_custom_event"
        and e["name"] == TIMELINE_EVENT
        and e["data"]["kind"] == "guard"
    ]


def test_guard_reports_a_clean_answer():
    assert guard_steps([AIMessage("Budget is $1,092,000.")]) == [
        {"checked": 1, "failed": 0, "outcome": "ok"}
    ]


def test_guard_reports_a_retry_then_a_mark():
    steps = guard_steps([AIMessage("Budget is $43,000."), AIMessage("Budget is $43,000.")])
    assert [s["outcome"] for s in steps] == ["retry", "marked"]
    assert all(s["checked"] == 1 and s["failed"] == 1 for s in steps)


def test_guard_is_silent_without_figures():
    assert guard_steps([AIMessage("Done.")]) == []


def test_guard_counts_the_figures_of_an_approval_note():
    steps = guard_steps(
        [_approval("Switch to CIS 69999999 for 50%."), AIMessage("Done.")], "Look at 50%"
    )
    assert steps[0] == {"checked": 2, "failed": 1, "outcome": "retry"}


def test_a_marked_text_is_not_counted_again():
    # The guard hides marks before counting: a text that already carries one has no figure left.
    assert guard_steps([AIMessage("About ⟦unverified:42%⟧ of it.")]) == []
