"""The checkpoint serializer restores exactly the listed types, with no warning."""

from __future__ import annotations

import dataclasses
import logging

import pytest
from ag_ui.core import Context
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde import jsonplus
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from typing_extensions import TypedDict

from agent import CHECKPOINT_TYPES, checkpointer

WARNING = "Deserializing unregistered type"
BLOCKED = "Blocked deserialization of"


@pytest.fixture(autouse=True)
def fresh_warning_state(monkeypatch: pytest.MonkeyPatch):
    """Each type warns once per process; reset so an earlier test cannot hide a warning."""
    monkeypatch.setattr(jsonplus, "_warned_unregistered_types", set())
    monkeypatch.setattr(jsonplus, "_warned_blocked_types", set())


# Dataclass instances are what the serializer rebuilds by import path; the
# allowlist, not the process-wide STRICT_MSGPACK_ENABLED flag (read once at
# import, langgraph/checkpoint/serde/_msgpack.py:12), decides what is restored
# once it is passed to the constructor (jsonplus.py:129-141, :610-631).
@dataclasses.dataclass
class Unlisted:
    value: str


def samples() -> dict[tuple[str, str], object]:
    return {("ag_ui._generated.models", "Context"): Context(description="d", value="v")}


def test_every_listed_checkpoint_type_survives_strict_mode(caplog: pytest.LogCaptureFixture):
    serde = JsonPlusSerializer(allowed_msgpack_modules=CHECKPOINT_TYPES)
    found = samples()
    assert set(found) == set(CHECKPOINT_TYPES)
    with caplog.at_level(logging.WARNING):
        for sample in found.values():
            restored = serde.loads_typed(serde.dumps_typed(sample))
            assert type(restored) is type(sample)
            assert restored == sample
    assert WARNING not in caplog.text
    assert BLOCKED not in caplog.text


def test_an_unlisted_type_is_not_restored_in_strict_mode(caplog: pytest.LogCaptureFixture):
    serde = JsonPlusSerializer(allowed_msgpack_modules=CHECKPOINT_TYPES)
    with caplog.at_level(logging.WARNING):
        restored = serde.loads_typed(serde.dumps_typed(Unlisted("x")))
    assert not isinstance(restored, Unlisted)
    assert BLOCKED in caplog.text


class State(TypedDict):
    context: list[Context]
    answer: str


def ask(state: State) -> dict[str, str]:
    return {"answer": interrupt("approve?")}


def test_an_interrupted_graph_resumes_in_strict_mode(caplog: pytest.LogCaptureFixture):
    builder = StateGraph(State)
    builder.add_node("ask", ask)
    builder.add_edge(START, "ask")
    builder.add_edge("ask", END)
    graph = builder.compile(checkpointer=checkpointer())
    config: RunnableConfig = {"configurable": {"thread_id": "t1"}}
    context = [Context(description="d", value="v")]

    with caplog.at_level(logging.WARNING):
        graph.invoke({"context": context, "answer": ""}, config)
        result = graph.invoke(Command(resume="yes"), config)

    assert result["answer"] == "yes"
    assert type(result["context"][0]) is Context
    assert result["context"] == context
    assert WARNING not in caplog.text
    assert BLOCKED not in caplog.text


def test_the_checkpointer_is_a_memory_saver():
    assert isinstance(checkpointer(), MemorySaver)
