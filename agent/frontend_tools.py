"""Frontend tools: the human-in-the-loop approval.

The tool pauses the graph with LangGraph's `interrupt()`, so the pharmacist
approves or rejects in the web app before anything is carried out. The plan it
shows and the effects it applies are built by code from the store; the model
only supplies the CIS, the note and the alternatives it cites, and the code
checks the alternatives.
"""

from __future__ import annotations

import json
import re
from typing import Annotated, cast

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolCallId, tool
from langgraph.types import interrupt

from figure_guard import provenance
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


# A CIS written in a note, marks included: eight digits bounded only by other
# digits, so "CIS12345678" is the CIS 12345678. `\d` (not `[0-9]`, unlike
# CIS_RE below) is on purpose: a CIS written in another script is refused.
CIS_TOKEN_RE = re.compile(r"(?<!\d)\d{8}(?!\d)")

MALFORMED_MESSAGE = "The answer could not be applied. Nothing was changed."
MAX_ECHO_CHARS = 40
MAX_NOTE_CHARS = 2000

# A CIS as the BDPM writes it: exactly eight ASCII digits (\d would also match other scripts).
CIS_RE = re.compile(r"[0-9]{8}")


def _echo(value: object) -> str:
    """A client value as JSON, cut so an odd or huge one cannot flood the receipt."""
    return json.dumps(value, default=str)[:MAX_ECHO_CHARS]


def _answer_problem(approved: object, chosen: object, shown: list[str]) -> str | None:
    """Why an answer cannot be applied: None when it can, "" when the user rejected."""
    if approved is False:
        return ""
    if approved is not True:
        return "malformed answer: approved is not a boolean"
    if not isinstance(chosen, list):
        return "malformed answer: effectIds is not a list"
    for effect_id in chosen:
        if not isinstance(effect_id, str):
            return f"malformed answer: effect id is not a string: {_echo(effect_id)}"
    for effect_id in chosen:
        if effect_id not in shown:
            return f"malformed answer: unknown effect: {_echo(effect_id)}"
    for effect_id in chosen:
        if chosen.count(effect_id) > 1:
            return f"malformed answer: repeated effect: {_echo(effect_id)}"
    if not chosen:
        return "no effect was selected"
    return None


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
    # Bounds first: a malformed CIS never reaches the store, and neither it nor
    # an oversized note is echoed or interrupted on in full.
    shortage = store.shortage(cis) if CIS_RE.fullmatch(cis) else None
    if shortage is None:
        return _receipt(
            "refused", cis[:MAX_ECHO_CHARS], "Nothing was changed.", reason=f"unknown shortage: {_echo(cis)}"
        )
    if len(note) > MAX_NOTE_CHARS:
        return _receipt(
            "refused",
            cis,
            "Nothing was changed.",
            reason=f"note too long: {len(note)} characters (max {MAX_NOTE_CHARS})",
        )
    thread_id = config.get("configurable", {}).get("thread_id", "")
    if not thread_id:
        # Without a conversation id the idempotency key is shared by every thread.
        return _receipt(
            "refused",
            cis,
            "The conversation could not be identified. Nothing was changed.",
            reason="missing thread id",
        )
    known = {a["cis"] for a in store.alternatives(cis)}
    # A CIS written in the note counts as cited: marks hold it too.
    cited_in_note = [n for n in CIS_TOKEN_RE.findall(note) if n != cis]
    for other in [*alternative_cis, *cited_in_note]:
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
    # The sources are serialised as the tools returned them to the model.
    effects[0]["detail"]["provenance"] = provenance(
        note,
        [
            ("get_shortage", json.dumps(shortage, indent=2)),
            ("list_alternatives", json.dumps(store.alternatives(cis), indent=2)),
        ],
    )
    shown = [e["id"] for e in effects]
    # The graph re-runs this body on resume: nothing may be written before the
    # interrupt returns.
    args = {
        "cis": cis,
        "product": shortage["name"],
        "priority": shortage["priority"],
        "sourceDate": store.snapshot.published.isoformat(),
        "effects": effects,
    }
    if escalation:
        args["escalation"] = True
    response = interrupt({"reason": "request_approval", "toolCallId": tool_call_id, "plan": args})
    answer = _decision(response)
    chosen = answer.get("effectIds")
    # Fail closed: an id that was not shown, a repeated id or a missing list rejects the whole answer.
    problem = _answer_problem(answer.get("approved"), chosen, shown)
    if problem is not None:
        if problem == "":
            return _receipt("rejected", cis, "Rejected by the user. Nothing was changed.", declined=shown)
        return _receipt("rejected", cis, MALFORMED_MESSAGE, declined=shown, reason=problem)

    key = f"{thread_id}:{tool_call_id}"
    # _answer_problem has checked that chosen is a list of shown string ids.
    applied = store.apply_effects(key, cis, cast("list[str]", chosen), {"note": note, "alternativeCis": alternative_cis})
    return _receipt(
        "approved",
        cis,
        "Approved by the user. The prescriber note was recorded.",
        approved=applied,
        declined=[i for i in shown if i not in applied],
    )

