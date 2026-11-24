"""Middleware that reports the tokens and cost of each orchestrator answer.

It emits one `model` timeline step per model answer that carries token usage.
It is added last in the middleware list: `after_model` hooks run in reverse
order, so it sees the answer before the figure guard can jump back to the model
and discard it, and a retried call is counted like any other.
"""

from __future__ import annotations

from typing import Any

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage

from models import ORCHESTRATOR_MODEL
from pricing import cost_usd
from timeline import emit, make_step


class UsageTimelineMiddleware(AgentMiddleware):
    def after_model(self, state, runtime) -> dict[str, Any] | None:
        # The synchronous path has no event loop to report on: it reports nothing.
        return None

    async def aafter_model(self, state, runtime) -> dict[str, Any] | None:
        messages = state["messages"]
        last = messages[-1] if messages else None
        usage = last.usage_metadata if isinstance(last, AIMessage) else None
        if usage:
            input_tokens = usage.get("input_tokens", 0)
            output_tokens = usage.get("output_tokens", 0)
            # No config: the running asyncio context carries the run.
            await emit(
                make_step(
                    "supervisor",
                    "model",
                    ORCHESTRATOR_MODEL,
                    None,
                    input=input_tokens,
                    output=output_tokens,
                    costUsd=cost_usd(ORCHESTRATOR_MODEL, input_tokens, output_tokens),
                )
            )
        return None
