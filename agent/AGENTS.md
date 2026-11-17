# AGENTS.md — agent/ (Python)

## Scope

FastAPI + LangGraph service exposing the `pharma_shortage_agent` graph over AG-UI on `127.0.0.1:8123` (`/copilotkit/agents/pharma_shortage_agent`), plus the data routes `GET /api/shortages/signals` and `POST /api/shortages/reset`. The Next runtime calls the agent (`/api/copilotkit`); the browser calls the agent directly on the `/api/shortages/*` routes only. The web app lives at the repo root (`src/`), not here. Demo, not for clinical use.

The agent has no data tool yet: `build_agent()` passes `tools.build_agent_tools()` (an empty list). The store serves the signals route only.

## Commands

- Resync the environment: `uv sync` (run by `sfw pnpm install` through `scripts/agent-sync.mjs`, which keeps the malware check and explains an api.osv.dev outage).
- Dev server: `uv run uvicorn main:app --host 127.0.0.1 --port 8123 --reload`.
- Tests: `uv run pytest -q`. They run offline: `tests/conftest.py` sets a fake key and the model is simulated or stopped before any network call. `tests/test_brand_names.py` walks `src/`, `agent/` and `e2e/` for blocklisted names.
- Add a dependency: `uv add <pkg>`, then check `exclude-newer`, `no-build` and `malware-check` in `pyproject.toml` do not refuse it. An exception is exact and justified, never a loosened rule.

## Conventions

- `load_dotenv()` at the top of the module, **before** any import that reads the environment (`main.py`, `agent.py`).
- `from __future__ import annotations`; English docstrings.
- Flat imports (`from tools import build_agent_tools`) resolve only when the process starts with `agent/` as the working directory: run `uv run ...` from `agent/`, never from the repo root.
- One module per role: `shortage_store.py` (`ShortageStore`, `get_store()`), `shortage_api.py`, `tools.py`, `frontend_tools.py`, `isolated_subagents.py`, `figure_guard.py` + `figure_guard_middleware.py`, `origin_guard.py`, `models.py`, `prompts.py`.
- **BDPM data layout.** `data/snapshots/<YYYY-MM-DD>/` (repo root) holds the raw files as downloaded plus `manifest.json` (sha256 per file) and an optional UTF-8 `synthetic_dispo.tsv`. `bdpm.py` decodes and splits; `snapshot.py` assembles a `Snapshot`. Loaders strip every field; `read_rows` does not (empty trailing columns are real). `scripts/collect_snapshot.py` is standalone (no flat imports), writes bytes untouched, and is atomic: it downloads into `.<date>.partial` and renames it to `<date>` only once every file and the manifest are written (a failure removes the partial folder; an existing dated folder makes the rename fail).
- **Alternatives never cross the active-substance set** (`alternatives.py`): same `SA` substance codes, same form, same dosage key `(substance, dosage, dosage reference)` (`CompoRow.reference` is column 6 of `CIS_COMPO_bdpm.txt`), different holder. A candidate is excluded when a latest line without CIP13 has status 1 (shortage) or 3 (discontinued); any status 2, or status 1/3 on a given CIP13, makes it `tension`. The priority rule lives only in `priority.py`; `signals.latest_dispo` is the single per-(CIS, CIP13) dedupe.
- **Pitfall: BDPM files are cp1252 with CRLF.** Never re-save, decode-and-rewrite or let git normalise them: `.gitattributes` marks `data/snapshots/**` and `tests/data/bdpm/**` as `-text`. Write cp1252 fixtures from Python as bytes (editors save UTF-8).
- A `@tool` docstring is the description the model sees: English only; changing it changes the agent's behaviour.
- Prompts are upper-case constants in `prompts.py`; no spec or plan identifier in any text sent to the model.

## Boundaries

- `agent/` is covered by neither ESLint nor tsconfig: `sfw pnpm lint` and `sfw pnpm build` say nothing about this folder.
- **Single source of data.** Every figure comes from `get_store()` — a process-wide singleton, not the FastAPI lifespan, because tools run outside requests and in threads; a `threading.Lock` guards loading, reads and `reset`. `ShortageStore(snapshot_root)` loads lazily on first access (the two newest dated folders: active and previous); `SNAPSHOT_ROOT` overrides the default `<repo>/data/snapshots`. `POST /api/shortages/reset` drops the loaded snapshots so the next access reloads from disk.
- **`GET /api/shortages/signals?since=YYYY-MM-DD`** answers `{snapshotDate, sourceUpdated, since, signals}` (camelCase signals: `cis, cip13, name, holder, kind, status, label, updated, ansmUrl, isMitm, alternatives, priority, synthetic`; `name`/`holder` are null when the CIS is not in the specialties file). Default `since` = `sourceUpdated` (else `snapshotDate`) minus 14 days: BDPM is published monthly, so a window from the collection date would hide nearly everything. Signals are `signals_since` plus, when a previous snapshot exists, `diff` (status changes and removals, listed when the active snapshot date is not before `since`), ordered HIGH, MEDIUM, LOW, then newest first within a priority. `alternatives` counts `available` same-substance alternatives; a `removed` signal is `LOW` with 0. An invalid `since` is 422; no snapshot folder is 503 with a `detail`, and the rest of the app still runs.
- **Pitfall: per-snapshot indexes are `lru_cache`d** (`alternatives._indexes`, `maxsize=2`): `Snapshot` is `@dataclass(frozen=True, eq=False)` so it hashes by identity. Never compare Snapshots by value, and never make it value-hashable (every call would rebuild ~32k compo rows, 0.2 s each).
- **Approval.** `request_approval` (`frontend_tools.py`) interrupts via `copilotkit_interrupt` and relays the decision as JSON `{outcome, message}`; anything but `{"approved": true}` is a rejection. LangGraph re-runs the tool body on resume, so nothing may be written before the interrupt. It is registered in no agent yet (`hitl_tools` only feeds the emitted tool names in `main.py`).
- **Figure guard.** `FigureGuardMiddleware.after_model` checks the orchestrator's text: every $ amount, % and count must equal a value from this turn's tool results or the user's text (the guard's store snapshot is empty for now); K/M/B amounts are admitted within half a unit of the decimals actually written. On failure one retry (the wrong message stays in state, its streamed tool calls dropped from `additional_kwargs` or Mistral answers 400), then the mark `⟦unverified:RAW⟧`. `tests/data/figure_cases.json` is shared with the TypeScript rule (`src/lib/figure-guard.ts`) through `e2e/specs/figure-guard.unit.spec.ts`: change the cases, both rules and both runners together. A subagent's figures are backed by `artifact["sources"]` (`content_and_artifact` tools), not its prose. Middleware order in `agent.py`: `CopilotKitMiddleware()`, `FigureGuardMiddleware()`.
- CORS is limited to `FRONTEND_ORIGIN` (default `http://localhost:3000`), methods GET and POST. `OriginGuardMiddleware` (`origin_guard.py`, plain ASGI, added before `CORSMiddleware` so CORS stays outermost) answers 403 `{"detail": "Origin not allowed"}` to any request other than GET/HEAD/OPTIONS whose `Origin` is outside `ALLOWED_ORIGINS`. A request without `Origin` passes: the web runtime calls the agent server-side.
- `main.py` stops at import with `MISTRAL_API_KEY is missing: copy agent/.env.example to agent/.env and set it.` when the key is absent or blank; stub and offline stacks pass a fake key. `agent/.env` is not readable by agents — to check it is set, print only `bool(os.environ.get("MISTRAL_API_KEY"))`.
- **Subagents run in a `ThreadPoolExecutor` by design**: LangChain callbacks do not cross the thread boundary, which keeps internal events out of the chat. Do not replace them with `subagents=[...]`. A subagent tool is an async `content_and_artifact` tool built on `isolated_subagents._run_subagent`: the thread streams the subagent's `updates` and, for each tool call it makes, schedules `adispatch_custom_event("subagent_step", {toolCallId, tool, args})` on the parent's loop (args cut to `MAX_STEP_ARGS_CHARS`). It needs a parent run to dispatch into: call it through a graph or a runnable, never bare. `tests/test_subagent_steps.py` defines its own stand-in tool; none ships yet.
- `MemorySaver` is the checkpointer: state does not survive a server restart, on purpose for the demo.
- Models: every Mistral client is built in `models.py` — dated ids, timeout, a single attempt except one retry of a 429 that arrives before any chunk (after `Retry-After` seconds when 0..`RATE_LIMIT_MAX_WAIT_S` = 8, after 2 s when the header is missing or not a number, failing at once above 8/negative/NaN; at most one retry per call). The orchestrator uses `_StreamingToolCallMistral`: Mistral delivers a tool call in one chunk, which `ag_ui_langgraph` would ignore without this re-splitting. Switches: `ORCHESTRATOR_PARALLEL_TOOL_CALLS`, `SUBAGENT_MODEL` (shipped `ministral-14b-2512`). Every model call logs one line `model_usage model=<id> input=N output=N total=N` on `uvicorn.error`; no prompt, answer or key is logged. TODO: verify current Mistral limits — docs and the local measurement (2 requests/min in free mode on 2026-11-07, 120 on pay-as-you-go on 2026-11-08) disagree.
- `build_agent()` is called from `main.py` and `tests/test_agent_tools.py`, which pins the empty tool list and that no harness file or `task` tool is bound. The `mistral` harness profile (removes the virtual file system and the `task` tool) is registered as an import side effect of `agent.py`, so `isolated_subagents` relies on `agent.py` having been imported. `main.py` sets `emit_messages=False`: orchestrator text is not streamed.

↑ See root `AGENTS.md` for Working Principles.

## Meta — keep this file alive

- A stale rule is deleted, not left in place.
- Every added rule traces to an observed fact; otherwise `TODO: verify`.
- Never update without explicit confirmation. Above 150 lines, condense before adding.
