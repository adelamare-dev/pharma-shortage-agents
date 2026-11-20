"""Data tools of the agent.

Every figure a tool returns comes from the shortage store
(`shortage_store.get_store()`); this module holds no data of its own.
`get_shortage` and `list_alternatives` are the substitution subagent's tools;
the orchestrator gets `build_agent_tools()`.
"""

from __future__ import annotations

import json

from langchain_core.tools import BaseTool, tool

from frontend_tools import MAX_ECHO_CHARS
from shortage_store import get_store

UNKNOWN_CIS = "no shortage record for this CIS"


def _unknown(cis: str) -> str:
    return json.dumps({"cis": cis[:MAX_ECHO_CHARS], "error": UNKNOWN_CIS}, indent=2)


@tool
def get_shortage(cis: str) -> str:
    """Get the shortage state of one drug (CIS): name, holder, whether it is an
    essential drug (MITM), its priority, its latest availability lines and the
    ANSM page.

    Returns a JSON object, or an object with an `error` when the CIS has no
    shortage record.

    Args:
        cis: The CIS code of the drug (8 digits).
    """
    shortage = get_store().shortage(cis)
    return _unknown(cis) if shortage is None else json.dumps(shortage, indent=2)


@tool
def list_alternatives(cis: str) -> str:
    """List the alternatives of one drug (CIS) that have the same active
    substance, form and dosage but another holder.

    Returns a JSON list (empty when there is none), or an object with an
    `error` when the CIS has no shortage record.

    Args:
        cis: The CIS code of the drug (8 digits).
    """
    store = get_store()
    if store.shortage(cis) is None:
        return _unknown(cis)
    return json.dumps(store.alternatives(cis), indent=2)


def build_agent_tools() -> list[BaseTool]:
    """The tools the orchestrator may call."""
    # Imported here: `isolated_subagents` imports this module's data tools.
    from frontend_tools import request_approval
    from isolated_subagents import assess_substitution

    return [assess_substitution, request_approval]
