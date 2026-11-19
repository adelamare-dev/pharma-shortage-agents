"""Frontend tools: the human-in-the-loop approval.

The tool pauses the graph with `copilotkit_interrupt()`, so the pharmacist
approves or rejects in the web app before anything is carried out. The plan it
shows and the effects it applies are built by code from the store; the model
only supplies the CIS, the note and the alternatives it cites, and the code
checks the alternatives.
"""

from __future__ import annotations

import json
from typing import Annotated

from copilotkit.langgraph import copilotkit_interrupt
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolCallId, tool

from shortage_store import get_store


def _decision(response: object) -> dict:
    """The user's answer as a dict; anything unreadable is an empty answer."""
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except ValueError:
            return {}
    return response if isinstance(response, dict) else {}


PRESCRIBER_NOTE = "prescriber_note"
NO_ALTERNATIVE_TEXT = (
    "No same-substance alternative exists in the BDPM. "
    "A therapeutic alternative is a clinical decision: escalate to the prescribing team."
)


def _receipt(
    outcome: str,
    cis: str,
    message: str,
    approved: list[str] | None = None,
    declined: list[str] | None = None,
    **extra: str,
) -> str:
    """The tool's only return shape: the model quotes `message`."""
    return json.dumps(
        {
            "outcome": outcome,
            "cis": cis,
            **extra,
            "approved": approved or [],
            "declined": declined or [],
            "message": message,
        }
    )


@tool
def request_approval(
    cis: str,
    note: str,
    alternative_cis: list[str],
    config: RunnableConfig,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> str:
    """Ask the pharmacist to approve a substitution plan for a drug in shortage
    before anything is recorded.

    Returns a JSON object: outcome ('approved', 'rejected' or 'refused'), the
    effects approved and declined, and a message to relay.

    Args:
        cis: The CIS code of the drug in shortage.
        note: A short English note for the prescriber. It cites each alternative
            by its CIS and its name, as the tools returned them.
        alternative_cis: The CIS codes of the same-substance alternatives the note cites.
    """
    store = get_store()
    shortage = store.shortage(cis)
    if shortage is None:
        return _receipt("refused", cis, "Nothing was changed.", reason=f"unknown shortage: {cis}")
    known = {a["cis"] for a in store.alternatives(cis)}
    for other in alternative_cis:
        if other not in known:
            return _receipt(
                "refused",
                cis,
                "The plan names an alternative the data does not support. Nothing was changed.",
                reason=f"not a same-substance alternative: {other}",
            )

    if known and not alternative_cis:
        # The model named none although the data has some: the code names them,
        # with the values the store holds.
        alternative_cis = [a["cis"] for a in store.alternatives(cis)]
        listed = "; ".join(
            f"{a['name']} (CIS {a['cis']}, {a['availability']})" for a in store.alternatives(cis)
        )
        note = f"{note} Same-substance alternatives in the BDPM: {listed}.".strip()
    escalation = not known
    if escalation and not note.startswith(NO_ALTERNATIVE_TEXT):
        note = f"{NO_ALTERNATIVE_TEXT} {note}".strip()
    effects = [
        {
            "id": PRESCRIBER_NOTE,
            "type": PRESCRIBER_NOTE,
            "label": "Prescriber note",
            "checked": True,
            "detail": {"note": note, "sources": [{"cis": cis, "ansmUrl": shortage["ansmUrl"]}]},
        }
    ]
    shown = [e["id"] for e in effects]
    # The graph re-runs this body on resume: nothing may be written before the
    # interrupt returns.
    args = {"cis": cis, "product": shortage["name"], "priority": shortage["priority"], "effects": effects}
    if escalation:
        args["escalation"] = True
    _, response = copilotkit_interrupt(action="request_approval", args=args)
    answer = _decision(response)
    chosen = answer.get("effectIds")
    # Fail closed: an id that was not shown, a repeated id or a missing list rejects the whole answer.
    valid = (
        answer.get("approved") is True
        and isinstance(chosen, list)
        and bool(chosen)
        and all(isinstance(i, str) and i in shown for i in chosen)
        and len(set(chosen)) == len(chosen)
    )
    if not valid:
        return _receipt("rejected", cis, "Rejected by the user. Nothing was changed.", declined=shown)

    key = f"{config.get('configurable', {}).get('thread_id', '')}:{tool_call_id}"
    applied = store.apply_effects(key, cis, chosen, {"note": note, "alternativeCis": alternative_cis})
    return _receipt(
        "approved",
        cis,
        "Approved by the user. The prescriber note was recorded.",
        approved=applied,
        declined=[i for i in shown if i not in applied],
    )

