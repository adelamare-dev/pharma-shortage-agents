"""Pharma shortage agent: the orchestrator and its middleware."""

from __future__ import annotations

from dotenv import load_dotenv

load_dotenv()

from typing import Any

from copilotkit import CopilotKitMiddleware
from deepagents import (
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from langchain.agents.middleware import AgentMiddleware
from langgraph.checkpoint.memory import MemorySaver

from figure_guard_middleware import FigureGuardMiddleware
from models import orchestrator_chat_model
from prompts import ORCHESTRATOR_PROMPT
from tools import build_agent_tools

# Deep Agents adds a virtual filesystem and a `task` tool by default. The demo
# agent needs neither: its subagents run as isolated tools. The profile key is
# the provider name `ChatMistralAI` reports, so it applies to every Mistral
# client in the process.
register_harness_profile(
    "mistral",
    HarnessProfile(
        excluded_tools=frozenset(
            {"ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep"}
        ),
        general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
    ),
)


def build_agent():
    """Build the shortage orchestrator."""
    # Typed with `Any` state: CopilotKitMiddleware declares its own state schema,
    # which the invariant `AgentMiddleware` parameter does not accept as `AgentState`.
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        CopilotKitMiddleware(),
        FigureGuardMiddleware(),
    ]
    return create_deep_agent(
        model=orchestrator_chat_model(),
        tools=build_agent_tools(),
        system_prompt=ORCHESTRATOR_PROMPT,
        middleware=middleware,
        checkpointer=MemorySaver(),
    )
