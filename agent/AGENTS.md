# AGENTS.md — agent/ (Python)

## Scope

FastAPI + LangGraph service exposing the `finance_erp_agent` graph over AG-UI on `127.0.0.1:8123`, plus the ERP data routes `GET /api/erp/snapshot`, `GET /api/erp/datasets/{id}` and `POST /api/erp/reset`. The Next runtime calls the agent (`/api/copilotkit`); the browser calls the agent directly on the `/api/erp/*` routes only. The web app lives at the repo root (`src/`), not here.

This copy is pending transformation into the pharma shortage demo (root `AGENTS.md`, `SETUP/plans/`): `erp_*` modules and `finance_erp_agent` will be renamed.

## Commands

- Resync the environment: `uv sync` (run by `pnpm install` through `scripts/agent-sync.mjs`, which keeps the malware check and explains an api.osv.dev outage).
- Dev server: `uv run uvicorn main:app --host 127.0.0.1 --port 8123 --reload`.
- Tests: `uv run pytest -q`. They run offline: `tests/conftest.py` sets a fake key and the model is simulated or stopped before any network call. `tests/test_brand_names.py` walks `src/` and `agent/` for blocklisted brand names.
- Add a dependency: `uv add <pkg>`, then check `exclude-newer`, `no-build` and `malware-check` in `pyproject.toml` do not refuse it. An exception is exact and justified, never a loosened rule.

## Conventions

- `load_dotenv()` at the top of the module, **before** any import that reads the environment (`main.py`, `agent.py`).
- `from __future__ import annotations`; English docstrings.
- Flat imports (`from tools import research_tools`) resolve only when the process starts with `agent/` as the working directory: run `uv run ...` from `agent/`, never from the repo root.
- One domain module per role: `erp_seed.py`, `erp_store.py` (`ErpStore`, `get_store()`), `erp_datasets.py`, `erp_calendar.py`, `erp_api.py`, `erp_aggregates.py`, `tools.py`, `frontend_tools.py`, `isolated_subagents.py`, `figure_guard.py` + `figure_guard_middleware.py`, `reference_dashboard.py` + `reference_fallback.py`, `origin_guard.py`, `models.py`, `prompts.py`.
- A `@tool` docstring is the description the model sees: English only; changing it changes the agent's behaviour.
- Prompts are upper-case constants in `prompts.py`; no spec or plan identifier in any text sent to the model.

## Boundaries

- `agent/` is covered by neither ESLint nor tsconfig: `pnpm lint` and `pnpm build` say nothing about this folder.
- **Single source of data.** Every figure comes from `get_store()` — a process-wide singleton, not the FastAPI lifespan, because tools run outside requests and in threads; a `threading.Lock` guards `reset` and the reads. Amounts are whole-dollar `int`; derived values (totals, KPIs, aging, `overdue`, quarter labels) are computed at read time. Tests pass a fixed `as_of` through the `store` fixture.
- **Dataset catalog.** `render_chat_visual` and `custom_chart` take a dataset identifier and bounded parameters, never figures; `build_dataset` raises `ValueError` outside bounds. `erp_datasets.py` must not import `erp_store` (the store imports it); quarter labels come from `erp_calendar.py`.
- **`update_dashboard` types.** Widget types are listed once in `WIDGET_TYPES` (`frontend_tools.py`), refused with "unknown widget type" otherwise; the tool answers JSON `{updated, replace, widgets, problems}` and the web applies only when `updated` is true.
- **Mutations.** `ErpStore` changes records only through `pay_bills` and `reorder`, each validated first and written second under one lock acquisition, each preceded by a read-only `preview_*`. Refusals are `ErpError` subclasses whose message goes back to the model as text. `request_approval` (`frontend_tools.py`) previews, interrupts via `copilotkit_interrupt`, then applies only the recomputed selection that is non-empty and within the `billIds`/`items` the card echoed — LangGraph re-runs the tool body on resume, so nothing may be written before the interrupt; it needs the tool's `RunnableConfig`, keyword-only. Results are JSON `{outcome, type, count, total, message}` and dispatch `erp_data_changed` with `dispatch_custom_event(..., config=config)`. `POST /api/erp/reset` calls `store.reset()`.
- **Figure guard.** `FigureGuardMiddleware.after_model` checks the orchestrator's text: every $ amount, % and count must equal a value from this turn's tool results, the store snapshot or the user's text; K/M/B amounts are admitted within half a unit of the decimals actually written. On failure one retry (the wrong message stays in state, its streamed tool calls dropped from `additional_kwargs` or Mistral answers 400), then the mark `⟦unverified:RAW⟧`. `tests/data/figure_cases.json` is shared with the TypeScript rule (`src/lib/figure-guard.ts`) through `e2e/specs/figure-guard.unit.spec.ts`: change the cases, both rules and both runners together. A subagent's figures are backed by `artifact["sources"]` (`content_and_artifact` tools), not its prose. Middleware order in `agent.py`: `CopilotKitMiddleware()`, `ReferenceFallbackMiddleware()`, `FigureGuardMiddleware()`.
- **Rules fallback.** On the reference request only, a 429 that survives the retry switches the rest of the turn to `build_reference_dashboard` → `update_dashboard(replace=True)` → a reply with no figure and no model call; that recipe tool is hidden from the model.
- CORS is limited to `FRONTEND_ORIGIN` (default `http://localhost:3000`), methods GET and POST. `OriginGuardMiddleware` (`origin_guard.py`, plain ASGI, added before `CORSMiddleware` so CORS stays outermost) answers 403 `{"detail": "Origin not allowed"}` to any request other than GET/HEAD/OPTIONS whose `Origin` is outside `ALLOWED_ORIGINS`. A request without `Origin` passes: the web runtime calls the agent server-side.
- `main.py` stops at import with `MISTRAL_API_KEY is missing: copy agent/.env.example to agent/.env and set it.` when the key is absent or blank; stub and offline stacks pass a fake key. `agent/.env` is not readable by agents — to check it is set, print only `bool(os.environ.get("MISTRAL_API_KEY"))`.
- **Subagents run in a `ThreadPoolExecutor` by design**: LangChain callbacks do not cross the thread boundary, which keeps internal events out of the chat. Do not replace them with `subagents=[...]`. `do_research` and `do_projections` are async tools: the thread streams the subagent's `updates` and, for each tool call it makes, schedules `adispatch_custom_event("subagent_step", {toolCallId, tool, args})` on the parent's loop (args cut to `MAX_STEP_ARGS_CHARS`). They need a parent run to dispatch into: call them through a graph or a runnable, never bare.
- `MemorySaver` is the checkpointer: state does not survive a server restart, on purpose for the demo.
- Models: every Mistral client is built in `models.py` — dated ids, timeout, a single attempt except one retry of a 429 that arrives before any chunk (after `Retry-After` seconds when 0..`RATE_LIMIT_MAX_WAIT_S` = 8, after 2 s when the header is missing or not a number, failing at once above 8/negative/NaN; at most one retry per call). The orchestrator uses `_StreamingToolCallMistral`: Mistral delivers a tool call in one chunk, which `ag_ui_langgraph` would ignore without this re-splitting. Switches: `ORCHESTRATOR_PARALLEL_TOOL_CALLS`, `SUBAGENT_MODEL` (shipped `ministral-14b-2512`). Every model call logs one line `model_usage model=<id> input=N output=N total=N` on `uvicorn.error`; no prompt, answer or key is logged. Free mode was measured at 2 requests/min per `ministral` model (2026-11-07) and pay-as-you-go at 120 requests/min (2026-11-08). TODO: verify current Mistral limits — docs and the local measurement disagree (spec §6, resolved at the first task).
- `build_agent()` is called from `main.py` and `tests/test_agent_tools.py`, which pins the exposed tool list. The `mistral` harness profile (removes the virtual file system and the `task` tool) is registered as an import side effect of `agent.py`, so `isolated_subagents` relies on `agent.py` having been imported. `main.py` sets `emit_messages=False`: orchestrator text is not streamed.

↑ See root `AGENTS.md` for Working Principles.

## Meta — keep this file alive

- A stale rule is deleted, not left in place.
- Every added rule traces to an observed fact; otherwise `TODO: verify`.
- Never update without explicit confirmation. Above 150 lines, condense before adding.
