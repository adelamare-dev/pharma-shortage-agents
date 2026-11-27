"""Thread-isolated subagent runner for the orchestrator's tools.

A subagent tool calls `_run_subagent`, which runs an internal Deep Agent inside
a ThreadPoolExecutor and so breaks LangChain callback propagation at the OS
thread boundary. This prevents subagent events from leaking to the parent's
astream_events() stream (and ultimately the frontend chat). The tools built on
it are `async`, use `response_format="content_and_artifact"` and return the
sources `_run_subagent` gives back as the artifact.

The tool calls the subagent makes are reported on purpose, as one custom
event each (`timeline_step`) dispatched from the parent's event loop, so the
chat card of the running tool can list them live while no other subagent
event crosses the thread boundary.

Pattern adapted from deep-agents/agent/tools.py.
"""

from __future__ import annotations

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Any, Callable

from langchain.agents.structured_output import ToolStrategy

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolCallId, tool
from pydantic import BaseModel, Field, ValidationError

from models import SUBAGENT_MODEL, SUBAGENT_RECURSION_LIMIT, subagent_chat_model
from pricing import cost_usd
from prompts import SUBSTITUTION_AGENT_PROMPT
from shortage_store import get_store
from timeline import Lane, TimelineStep, emit, make_step
from tools import get_shortage, list_alternatives

# Same logger as the server's own output, so the lines reach its log.
logger = logging.getLogger("uvicorn.error")

# A step shows its arguments as a short preview, never the full payload.
MAX_STEP_ARGS_CHARS = 120


class SubstitutionAssessment(BaseModel):
    """The substitution subagent's answer."""

    summary: str = Field(
        description="A few lines in English: the state of the drug and each alternative by CIS, name and availability."
    )
    alternative_cis: list[str] = Field(
        description="The CIS of each same-substance alternative list_alternatives returned; empty if none."
    )


def _stream_subagent(
    query: str,
    system_prompt: str,
    agent_tools: list,
    on_step: Callable[[TimelineStep], None],
    lane: Lane,
    response_format: type[BaseModel] | None = None,
) -> tuple[str, list[str]]:
    """Create and run a deep agent in the current (isolated) thread.

    Returns the subagent's answer and the text each of its own data tools
    returned: the figures it can legitimately quote. The answer is the JSON of
    its structured response when `response_format` is given and the subagent
    produced one, else its final text.
    """
    from deepagents import create_deep_agent

    # A copy per call: the client may be shared, the report target is not.
    model = subagent_chat_model().model_copy(
        update={
            "on_retry": lambda wait: on_step(
                make_step(lane, "retry", SUBAGENT_MODEL, None, waitS=wait)
            )
        }
    )
    agent = create_deep_agent(
        model=model,
        system_prompt=system_prompt,
        tools=agent_tools,
        response_format=ToolStrategy(response_format) if response_format else None,
        # No middleware — this runs in an isolated thread
    )

    final_state: dict[str, Any] | None = None
    # With a list of stream modes the runtime yields (mode, payload) tuples, but
    # the library stub types the items as a state dict, so unpacking needs a guard.
    for part in agent.stream(
        {"messages": [HumanMessage(content=query)]},
        config={"recursion_limit": SUBAGENT_RECURSION_LIMIT},
        stream_mode=["updates", "values"],
    ):
        if not isinstance(part, tuple):
            continue
        mode, chunk = part
        if mode == "values":
            final_state = chunk
            continue
        for update in chunk.values():
            messages = update.get("messages") if isinstance(update, dict) else None
            if not isinstance(messages, list):
                continue
            for message in messages:
                usage = message.usage_metadata if isinstance(message, AIMessage) else None
                if usage:
                    input_tokens = usage.get("input_tokens", 0)
                    output_tokens = usage.get("output_tokens", 0)
                    on_step(
                        make_step(
                            lane,
                            "model",
                            SUBAGENT_MODEL,
                            None,
                            input=input_tokens,
                            output=output_tokens,
                            costUsd=cost_usd(SUBAGENT_MODEL, input_tokens, output_tokens),
                        )
                    )
                for call in getattr(message, "tool_calls", None) or []:
                    # The structured answer is not a lookup: it is no step.
                    if response_format is None or call["name"] != response_format.__name__:
                        args = json.dumps(call.get("args") or {}, default=str)
                        on_step(
                            make_step(
                                lane,
                                "tool",
                                call["name"],
                                None,
                                args=args[:MAX_STEP_ARGS_CHARS],
                            )
                        )
    if final_state is None:
        raise RuntimeError("Subagent stream ended without a final state")
    own_tools = {getattr(t, "name", None) or t.__name__ for t in agent_tools}
    sources = [
        _content_text(m.content)
        for m in final_state["messages"]
        if isinstance(m, ToolMessage) and m.name in own_tools
    ]
    structured = final_state.get("structured_response")
    if isinstance(structured, BaseModel):
        return structured.model_dump_json(), sources
    return final_state["messages"][-1].content, sources


def _content_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part if isinstance(part, str) else part.get("text", "")
            for part in content
            if isinstance(part, str) or (isinstance(part, dict) and part.get("type") == "text")
        )
    return ""


async def _run_subagent(
    query: str,
    system_prompt: str,
    agent_tools: list,
    config: RunnableConfig,
    tool_call_id: str,
    lane: Lane = "substitution",
    response_format: type[BaseModel] | None = None,
) -> tuple[str, list[str]]:
    """Run the subagent in its own thread and report each of its tool calls."""
    loop = asyncio.get_running_loop()
    sends: list = []

    def on_step(step: TimelineStep) -> None:
        # Runs in the subagent thread: the event must be dispatched on the
        # parent's loop, where the parent's callbacks live.
        step["parentToolCallId"] = tool_call_id
        sends.append(asyncio.run_coroutine_threadsafe(emit(step, config), loop))

    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            result = await loop.run_in_executor(
                executor,
                _stream_subagent,
                query,
                system_prompt,
                agent_tools,
                on_step,
                lane,
                response_format,
            )
    finally:
        # The thread is done, raised or not: every send is registered. Finish
        # them before the card receives its result. `emit` logs a failed event
        # itself, so it cannot discard a finished answer.
        await asyncio.gather(
            *(asyncio.wrap_future(f) for f in sends), return_exceptions=True
        )
    return result


async def _emit_code_steps(cis: str, config: RunnableConfig, tool_call_id: str) -> None:
    """Report the two decisions code takes from the store before the subagent runs.

    The steps only feed the timeline: a store that fails here is logged and the
    assessment goes on, as a failed `emit` does.
    """
    try:
        store = get_store()
        shortage = store.shortage(cis)
        if shortage is None:
            return
        alternatives = store.alternatives(cis)
    except Exception as error:
        logger.warning("code steps skipped: %r", error)
        return
    available = sum(1 for a in alternatives if a["availability"] == "available")
    await emit(make_step("code", "code", "priority", tool_call_id, priority=shortage["priority"]), config)
    await emit(
        make_step(
            "code", "code", "find_alternatives", tool_call_id, available=available, total=len(alternatives)
        ),
        config,
    )


@tool(response_format="content_and_artifact")
async def assess_substitution(
    cis: str,
    config: RunnableConfig,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> tuple[str, dict]:
    """Assess how a drug in shortage can be substituted: its shortage state and
    the same-substance alternatives of other holders.

    Call it once per drug. Returns a JSON object: a short summary naming the
    alternatives by CIS and name, and alternative_cis, the CIS of each
    same-substance alternative.

    Args:
        cis: The CIS code of the drug in shortage (8 digits).
    """
    await _emit_code_steps(cis, config, tool_call_id)
    result, sources = await _run_subagent(
        f"Assess the substitution of the drug with CIS {cis}.",
        SUBSTITUTION_AGENT_PROMPT,
        [get_shortage, list_alternatives],
        config,
        tool_call_id,
        "substitution",
        SubstitutionAssessment,
    )
    try:
        assessment = SubstitutionAssessment.model_validate_json(result)
    except ValidationError:
        # No structured answer: keep the text and name no alternative.
        assessment = SubstitutionAssessment(summary=_content_text(result), alternative_cis=[])
    return assessment.model_dump_json(), {"sources": sources}
