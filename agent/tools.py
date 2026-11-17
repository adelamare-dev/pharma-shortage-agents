"""Data tools of the orchestrator.

Every figure a tool returns comes from the shortage store
(`shortage_store.get_store()`); this module holds no data of its own.
"""

from __future__ import annotations

from langchain_core.tools import BaseTool


def build_agent_tools() -> list[BaseTool]:
    """The tools the orchestrator may call. None yet."""
    return []
