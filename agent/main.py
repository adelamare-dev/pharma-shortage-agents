"""Pharma Shortage Agent — FastAPI + CopilotKit AG-UI entry point."""

import os
from typing import Optional, Union

from dotenv import load_dotenv

load_dotenv()

MISSING_KEY_MESSAGE = (
    "MISTRAL_API_KEY is missing: copy agent/.env.example to agent/.env and set it."
)


def require_api_key() -> None:
    """Stop the process at startup when the Mistral key is absent or blank.

    Without it every chat turn would fail later with a provider error; the
    operator should be told at the start, naming the file to fill in.
    """
    if not os.environ.get("MISTRAL_API_KEY", "").strip():
        raise SystemExit(MISSING_KEY_MESSAGE)


require_api_key()

from ag_ui_langgraph import add_langgraph_fastapi_endpoint
from copilotkit import LangGraphAGUIAgent
from copilotkit.langgraph import copilotkit_customize_config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agent import build_agent
from tools import build_agent_tools
from models import ORCHESTRATOR_RECURSION_LIMIT
from origin_guard import OriginGuardMiddleware
from shortage_api import router as shortage_router

# No interactive docs or schema: the demo's API is not meant to be browsed.
app = FastAPI(title="Pharma Shortage Agent", docs_url=None, redoc_url=None, openapi_url=None)

# The browser reads the shortage routes directly; only the web app's origin may.
# CORS only hides responses, so the guard also refuses a foreign-origin write.
ALLOWED_ORIGINS = [os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000")]
app.add_middleware(OriginGuardMiddleware, allowed_origins=ALLOWED_ORIGINS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
# Added last so it runs first: a page reaching the agent through a rebound DNS
# name carries a foreign Host and could otherwise read the responses.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.include_router(shortage_router)

agent_graph = build_agent()

# The orchestrator's text is not streamed: `FigureGuardMiddleware` checks it
# first, and the checked message reaches the chat in the run's final messages.
# Tool calls keep streaming so their cards appear early.
# Emit every tool call of the orchestrator so its card and, for the subagent
# tool, its steps show in chat.
_emit_tool_names = [t.name for t in build_agent_tools()]
agui_config = copilotkit_customize_config(
    emit_tool_calls=_emit_tool_names,
    emit_messages=False,
)
agui_config["recursion_limit"] = ORCHESTRATOR_RECURSION_LIMIT


class _StandardInterruptAgent(LangGraphAGUIAgent):
    """`LangGraphAGUIAgent` with the standard interrupt flags.

    The CopilotKit constructor does not forward them, and `clone()` re-creates
    the agent from its constructor arguments, so they must be explicit parameters.
    """

    def __init__(
        self,
        *,
        name: str,
        graph: CompiledStateGraph,
        description: Optional[str] = None,
        config: Union[Optional[RunnableConfig], dict] = None,
        enable_legacy_on_interrupt_event: bool = True,
        emit_interrupt_outcome: bool = False,
    ):
        super().__init__(name=name, graph=graph, description=description, config=config)
        self.enable_legacy_on_interrupt_event = enable_legacy_on_interrupt_event
        self.emit_interrupt_outcome = emit_interrupt_outcome


pharma_agent = _StandardInterruptAgent(
    name="pharma_shortage_agent",
    description=(
        "A drug shortage assistant for hospital pharmacies: it reads the "
        "shortage signals and helps the pharmacist plan an action. Demo, "
        "not for clinical use."
    ),
    graph=agent_graph,
    config=agui_config,
    enable_legacy_on_interrupt_event=False,
    emit_interrupt_outcome=True,
)

add_langgraph_fastapi_endpoint(
    app=app,
    agent=pharma_agent,
    path="/copilotkit/agents/pharma_shortage_agent",
)


@app.get("/health")
async def health():
    return {"status": "ok"}
