"""The single custom event that reports what a run does, step by step.

Every step of a run (a subagent's tool call, a code decision, a guard check, a
model call) travels as one `timeline_step` event, so the web can draw the run
from one stream. The step only names and describes what happened; it never
carries a figure the model made up.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Literal, TypedDict

from langchain_core.callbacks.manager import adispatch_custom_event
from langchain_core.runnables import RunnableConfig

TIMELINE_EVENT = "timeline_step"

Lane = Literal["supervisor", "substitution", "upstream", "code", "guard"]
Kind = Literal["tool", "code", "guard", "model", "retry"]
Scalar = str | int | float | bool | None

# Same logger as the server's own output, so the lines reach its log.
logger = logging.getLogger("uvicorn.error")


class TimelineStep(TypedDict):
    lane: Lane
    kind: Kind
    # Tool name, code function name, or dated model id.
    tech: str
    # The supervisor tool call this step belongs to.
    parentToolCallId: str | None
    data: dict[str, Scalar]


def make_step(
    lane: Lane,
    kind: Kind,
    tech: str,
    parent_tool_call_id: str | None = None,
    **data: Scalar,
) -> TimelineStep:
    return {
        "lane": lane,
        "kind": kind,
        "tech": tech,
        "parentToolCallId": parent_tool_call_id,
        "data": data,
    }


async def emit(step: TimelineStep, config: RunnableConfig | None = None) -> None:
    """Dispatch one step. A lost event is logged and never breaks the run."""
    try:
        await adispatch_custom_event(TIMELINE_EVENT, step, config=config)
    except Exception as error:
        logger.warning("%s event failed: %r", TIMELINE_EVENT, error)


# Strong references: the loop keeps only weak ones to its tasks.
_pending: set[asyncio.Task[None]] = set()


def spawn(step: TimelineStep) -> None:
    """Emit a step from synchronous code running inside the event loop.

    The task copies the current context, so it finds the run that is in
    progress. Without a running loop the step is logged and dropped.
    """
    try:
        task = asyncio.get_running_loop().create_task(emit(step))
    except RuntimeError:
        logger.warning("%s event dropped: no running loop", TIMELINE_EVENT)
        return
    _pending.add(task)
    task.add_done_callback(_pending.discard)
