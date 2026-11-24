from __future__ import annotations

import asyncio

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool

from figure_guard_middleware import FigureGuardMiddleware
from models import ORCHESTRATOR_MODEL
from tests.fakes import ScriptedReplies
from timeline import TIMELINE_EVENT
from usage_middleware import UsageTimelineMiddleware

USAGE = {"input_tokens": 11, "output_tokens": 7, "total_tokens": 18}


@tool
def get_budget() -> str:
    """Return the budget balance."""
    return '{"budget": 1092000}'


def reply(text: str, usage: dict | None = USAGE) -> AIMessage:
    return AIMessage(text, usage_metadata=usage)


def model_steps(replies: list[AIMessage], guarded: bool = False) -> list[dict]:
    middleware = [UsageTimelineMiddleware()]
    if guarded:
        middleware = [FigureGuardMiddleware(snapshot=lambda: {}), *middleware]
    agent = create_agent(
        ScriptedReplies(replies=replies), tools=[get_budget], middleware=middleware
    )

    async def collect():
        return [
            e
            async for e in agent.astream_events(
                {"messages": [HumanMessage("What is my budget?")]}, version="v2"
            )
        ]

    return [
        dict(e["data"])
        for e in asyncio.run(collect())
        if e["event"] == "on_custom_event"
        and e["name"] == TIMELINE_EVENT
        and e["data"].get("kind") == "model"
    ]


def test_each_supervisor_answer_reports_its_usage():
    steps = model_steps([reply("Done.")])
    assert len(steps) == 1
    assert steps[0]["lane"] == "supervisor"
    assert steps[0]["tech"] == ORCHESTRATOR_MODEL
    assert steps[0]["parentToolCallId"] is None
    assert steps[0]["data"] == {
        "input": 11,
        "output": 7,
        "costUsd": pytest.approx(18 * 0.2 / 1e6),
    }


def test_an_answer_without_usage_reports_nothing():
    assert model_steps([reply("Done.", usage=None)]) == []


def test_a_guard_retry_still_reports_both_calls():
    steps = model_steps([reply("Budget is $43,000."), reply("Budget is $1,092,000.")], guarded=True)
    assert len(steps) == 2
