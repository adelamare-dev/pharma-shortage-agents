"""Frontend tools: the human-in-the-loop approval.

The tool pauses the graph with `copilotkit_interrupt()`, so the pharmacist
approves or rejects in the web app before anything is carried out. The tool
only relays the decision; whatever is applied after an approval is decided by
the code that calls it, never by the model.
"""

from __future__ import annotations

import json

from copilotkit.langgraph import copilotkit_interrupt
from langchain_core.tools import tool


def _decision(response: object) -> dict:
    """The user's answer as a dict; anything unreadable is an empty answer."""
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except ValueError:
            return {}
    return response if isinstance(response, dict) else {}


def _outcome(outcome: str, message: str) -> str:
    """The tool's only return shape: the model quotes `message`."""
    return json.dumps({"outcome": outcome, "message": message})


@tool
def request_approval(action: str) -> str:
    """Ask the user to approve an action before it is carried out.

    Returns a JSON object: outcome ('approved' or 'rejected') and message.

    Args:
        action: One line describing the action the user is asked to approve.
    """
    # The graph re-runs this body on resume: nothing may be written before the
    # interrupt returns.
    _, response = copilotkit_interrupt(action="request_approval", args={"action": action})
    if _decision(response).get("approved") is not True:
        return _outcome("rejected", "Rejected by the user. Nothing was changed.")
    return _outcome("approved", "Approved by the user.")


# Human-in-the-loop tools: they execute on the backend via copilotkit_interrupt().
hitl_tools = [request_approval]
