from __future__ import annotations

import json

from ag_ui.core import Context
from copilotkit import CopilotKitMiddleware
from langchain_core.messages import HumanMessage

import agent
from tests.fakes import ScriptedToolCaller
from tools import build_agent_tools

ORIGINAL_DUMPS = json.dumps

REMOVED_TOOLS = {
    "ls",
    "read_file",
    "write_file",
    "edit_file",
    "delete",
    "glob",
    "grep",
    "task",
}


def test_the_orchestrator_has_the_substitution_and_approval_tools():
    assert [t.name for t in build_agent_tools()] == ["assess_substitution", "request_approval"]


def test_orchestrator_binds_no_harness_file_or_task_tool(monkeypatch):
    model = ScriptedToolCaller(script=[])
    monkeypatch.setattr(agent, "orchestrator_chat_model", lambda: model)
    agent.build_agent().invoke(
        {"messages": [HumanMessage(content="hello")]},
        config={"configurable": {"thread_id": "tools-test"}},
    )
    assert len(model.calls) == 1
    assert not model.bound_tools & REMOVED_TOOLS


def test_context_objects_reach_the_prompt_without_global_patch():
    note = CopilotKitMiddleware()._build_app_context_note(
        {
            "copilotkit": {
                "context": [Context(description="Current page", value="signals")]
            }
        }
    )
    assert note is not None
    assert "Current page" in note and "signals" in note
    assert json.dumps is ORIGINAL_DUMPS
