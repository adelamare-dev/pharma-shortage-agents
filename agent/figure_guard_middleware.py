"""Middleware that checks every figure and identifier the orchestrator writes.

It runs after each model call, on the message text and on the `note` argument
of any `request_approval` call. A text or note whose figures no tool result,
store number or user number backs, or whose CIS/CIP13 codes appear in no tool
result nor user message, gets one retry with a correction message; one that
still fails keeps its words, with the unbacked figures marked (a note keeps its
tool call). The
retry runs on the thread `... tool, ai(wrong), user(correction)`, which keeps
the roles in an order the provider accepts (the wrong message loses its tool
calls, so none is left unanswered). Once the retry has been judged, whether it
passes or is marked, both the wrong message and the correction are removed, so
no snapshot of the thread shows either.

The orchestrator's text is not streamed (the endpoint config turns message
emission off): the checked message reaches the chat in the final messages of
the run, while tool calls still stream.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from typing import Any, Literal, NamedTuple

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    RemoveMessage,
    ToolMessage,
)

from figure_guard import (
    Figure,
    allowed_identifiers,
    allowed_values,
    correction_with_hints,
    extract_figures,
    mark,
    rounding_hints,
    unverified,
)
from timeline import emit, make_step

class GuardCheck(NamedTuple):
    """What one check looked at: how many figures, how many failed, and what followed."""

    checked: int
    failed: int
    outcome: Literal["ok", "retry", "marked"]


CORRECTION_ID_PREFIX = "figure-guard-correction-"
APPROVAL_TOOL = "request_approval"


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part if isinstance(part, str) else part.get("text", "")
            for part in content
            if isinstance(part, str) or (isinstance(part, dict) and part.get("type") == "text")
        )
    return ""


def _source_texts(message: ToolMessage) -> list[str]:
    """The texts a tool message backs figures with.

    A subagent's reply is its own prose, so it carries the texts of the data
    tools it called as an artifact: those back the figures, not the prose.
    """
    artifact = message.artifact
    if isinstance(artifact, dict) and isinstance(artifact.get("sources"), list):
        return [s for s in artifact["sources"] if isinstance(s, str)]
    return [_text_of(message.content)]


def _is_correction(message: AnyMessage) -> bool:
    return isinstance(message, HumanMessage) and (message.id or "").startswith(
        CORRECTION_ID_PREFIX
    )


def _marked_content(content: Any, figures: list) -> Any:
    if isinstance(content, str):
        return mark(content, figures)
    return [
        {**part, "text": mark(part["text"], figures)}
        if isinstance(part, dict) and part.get("type") == "text"
        else part
        for part in content
    ]


def _without_tool_calls(ai: AIMessage) -> AIMessage:
    """Copy of a message with no tool call left anywhere.

    A streamed message also carries its calls in `additional_kwargs`, and the
    provider client re-sends those when `tool_calls` is empty.
    """
    extra = {k: v for k, v in ai.additional_kwargs.items() if k != "tool_calls"}
    return ai.model_copy(
        update={"tool_calls": [], "invalid_tool_calls": [], "additional_kwargs": extra}
    )


def _marked_notes(ai: AIMessage, notes: dict[int, list[Figure]]) -> AIMessage:
    """Copy of a message whose approval notes carry the unverified marks.

    The streamed copy in `additional_kwargs` is rewritten too, so both agree.
    """
    calls = [
        {**call, "args": {**call["args"], "note": mark(call["args"]["note"], notes[i])}}
        if i in notes
        else call
        for i, call in enumerate(ai.tool_calls)
    ]
    marked_by_id = {call["id"]: call["args"]["note"] for i, call in enumerate(calls) if i in notes}
    extra = dict(ai.additional_kwargs)
    streamed = []
    for item in extra.get("tool_calls", []):
        fn = item.get("function", {})
        if item.get("id") in marked_by_id and fn.get("name") == APPROVAL_TOOL:
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except ValueError:
                args = {}
            args["note"] = marked_by_id[item["id"]]
            item = {**item, "function": {**fn, "arguments": json.dumps(args)}}
        streamed.append(item)
    if "tool_calls" in extra:
        extra["tool_calls"] = streamed
    return ai.model_copy(update={"tool_calls": calls, "additional_kwargs": extra})


def _default_snapshot() -> dict:
    """No store figure is admitted yet: the guard accepts only tool texts and the user message."""
    return {}


class FigureGuardMiddleware(AgentMiddleware):
    """Verify the figures of each model text against this turn's data."""

    def __init__(self, snapshot: Callable[[], dict] | None = None) -> None:
        super().__init__()
        self._snapshot = snapshot or _default_snapshot

    def _verdict(self, state: AgentState) -> tuple[dict[str, Any] | None, GuardCheck | None]:
        messages: list[AnyMessage] = state["messages"]
        ai = messages[-1] if messages else None
        if not isinstance(ai, AIMessage):
            return None, None

        # The turn starts at the last message the user wrote.
        start = max(
            (
                i
                for i, m in enumerate(messages)
                if isinstance(m, HumanMessage) and not _is_correction(m)
            ),
            default=0,
        )
        turn = messages[start:]
        corrections = [m for m in turn if _is_correction(m)]
        # The wrong message of a retry sits right before its correction.
        discarded = [
            turn[i - 1]
            for i, m in enumerate(turn)
            if _is_correction(m) and i > 0 and isinstance(turn[i - 1], AIMessage)
        ]
        cleanup = [RemoveMessage(id=m.id) for m in (*discarded, *corrections) if m.id]

        text = _text_of(ai.content)
        note_calls = {
            i: call["args"]["note"]
            for i, call in enumerate(ai.tool_calls)
            if call["name"] == APPROVAL_TOOL and isinstance(call["args"].get("note"), str)
        }
        if not text.strip() and not note_calls:
            return ({"messages": cleanup} if cleanup else None), None

        tool_texts = [
            text for m in turn if isinstance(m, ToolMessage) for text in _source_texts(m)
        ]
        user_text = _text_of(messages[start].content) if messages else ""
        allowed = allowed_values(tool_texts, self._snapshot(), user_text)
        identifiers = allowed_identifiers(tool_texts, user_text)
        bad = unverified(text, allowed, identifiers)
        bad_notes = {
            i: figs
            for i, note in note_calls.items()
            if (figs := unverified(note, allowed, identifiers))
        }

        checked = len(extract_figures(text)) + sum(len(extract_figures(n)) for n in note_calls.values())
        failed = len(bad) + sum(len(figs) for figs in bad_notes.values())
        if checked == 0:
            return ({"messages": cleanup} if cleanup else None), None

        if not bad and not bad_notes:
            return ({"messages": cleanup} if cleanup else None), GuardCheck(checked, 0, "ok")

        if not corrections and ai.id:
            every = [*bad, *(fig for figs in bad_notes.values() for fig in figs)]
            raws = ", ".join(dict.fromkeys(fig.raw for fig in every))
            correction = correction_with_hints(raws, rounding_hints(every, tool_texts))
            return {
                "messages": [
                    _without_tool_calls(ai),
                    HumanMessage(
                        content=correction,
                        id=f"{CORRECTION_ID_PREFIX}{uuid.uuid4().hex}",
                    ),
                ],
                "jump_to": "model",
            }, GuardCheck(checked, failed, "retry")

        marked = ai
        if bad:
            marked = marked.model_copy(update={"content": _marked_content(ai.content, bad)})
        if bad_notes:
            marked = _marked_notes(marked, bad_notes)
        return {"messages": [marked, *cleanup]}, GuardCheck(checked, failed, "marked")

    @hook_config(can_jump_to=["model"])
    def after_model(self, state, runtime) -> dict[str, Any] | None:
        return self._verdict(state)[0]

    @hook_config(can_jump_to=["model"])
    async def aafter_model(self, state, runtime) -> dict[str, Any] | None:
        update, check = self._verdict(state)
        if check is not None:
            # No config: the running asyncio context carries the run.
            await emit(
                make_step(
                    "guard",
                    "guard",
                    "figure_guard",
                    None,
                    checked=check.checked,
                    failed=check.failed,
                    outcome=check.outcome,
                )
            )
        return update
