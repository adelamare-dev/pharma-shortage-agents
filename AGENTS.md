# AGENTS.md — Pharma Shortage Agents

> Repo-specific facts only. Target: under 150 lines.
> README, UI and this file are in English too. French regulatory terms are kept as-is: MITM, PUI, GHT, ANSM, BDPM, CIS, CIP.

## Project overview

Public demo repo, presented as a case study in `README.md`: an orchestration of AI agents that detects a drug shortage from BDPM snapshots, prioritizes it in code, and lets a supervisor plus sub-agents plan an action the pharmacist approves — the LLM never invents a figure or an alternative. It runs locally only. Not a product: **Demo, not for clinical use**.

**Current state:** the finance domain of the original skeleton is purged and the app starts on a live Signals tab (`data-testid="signals-panel"`) fed by the real snapshot in `data/snapshots/`, and a run brings the Run tab (vertical feed of the run) forward; `pharma_shortage_agent` plans an action the pharmacist approves, and each CIS or CIP13 of the plan note carries a provenance hover (`from <tool> · BDPM <date>`) computed agent-side. When a task renames files, update the paths table below in the same commit.

## Tech stack & key paths

| What | Where |
|---|---|
| Web: Next 16.4.6 (App Router), CopilotKit 1.88.0, React 19, Tailwind v4, shadcn/radix | `src/app`, `src/components`, `src/hooks`, `src/lib` |
| CopilotKit runtime → agent (only Next route) | `src/app/api/copilotkit/[[...slug]]/route.ts` |
| Brand, suggestions, UI text (single source) | `src/content/brand.ts`, `src/content/ui-text.ts` |
| Agent: FastAPI + LangGraph on `:8123` | `agent/main.py`, `agent/agent.py` (`pharma_shortage_agent`) |
| Agent data (store, routes under `/api/shortages`: `GET /signals`, `GET /notes`, `POST /reset`) | `agent/shortage_store.py` (`ShortageStore`, `get_store()`), `agent/shortage_api.py` |
| Signals panel, source footer, API client, types | `src/components/signals/signals-panel.tsx`, `src/components/ui/accordion.tsx`, `src/components/layout/source-footer.tsx`, `src/lib/shortage-api.ts`, `src/types/shortage.ts` |
| BDPM readers, dated snapshot loader | `agent/bdpm.py` (`load_dispo`, `load_compo`, ...), `agent/snapshot.py` (`load_snapshot`, `latest_snapshot_dirs`) |
| Signals, same-substance alternatives, priority (pure code) | `agent/signals.py` (`signals_since`, `diff`, `latest_dispo`), `agent/alternatives.py` (`find_alternatives`), `agent/priority.py` (`priority`) |
| Demo cases (one real CIS per scenario), BDPM to Ph. Eur. mapping | `agent/cases.py` (`load_cases`, `check_case`, `load_cep_monographs`), `data/cases.json`, `data/mapping/bdpm_to_ph_eur.csv` |
| Snapshot collector, real snapshots (committed) | `agent/scripts/collect_snapshot.py`, `data/snapshots/<YYYY-MM-DD>/` |
| Frozen two-snapshot e2e fixture and its generator (e2e runs on it, not on `data/snapshots/`) | `agent/scripts/build_e2e_fixture.py`, `e2e/fixtures/snapshots/`, `e2e/fixtures/cases.json` |
| Prompts, tools, subagents, models, guards | `agent/prompts.py`, `tools.py`, `frontend_tools.py`, `isolated_subagents.py`, `timeline.py` (the `timeline_step` event), `models.py`, `pricing.py` (`cost_usd`), `usage_middleware.py` (`UsageTimelineMiddleware`), `figure_guard*.py`, `origin_guard.py` |
| Figure guard cases (Python rule only) + web mark pattern, marks cut out before Markdown and drawn as badges after (`protectMarks`, the `remarkMarks` plugin, `BADGE_HREF`) | `agent/tests/data/figure_cases.json`, `src/lib/figure-guard.ts` (`MARK_RE`), `src/lib/marks.ts`, `src/components/chat/verified-markdown.tsx` (`VerifiedMarkdown`, `Badge`), `e2e/specs/marks.unit.spec.ts` |
| Run timeline: pure reducer, pure feed selector (rows, actors, run state), store fed by the shell's agent subscription, Signals / Run tabs, vertical feed | `src/lib/timeline-reducer.ts` (`reduceTimeline`, `parseTimelineStep`), `src/lib/run-feed.ts` (`feedRows`, `usageHostId`, `runState`), `src/lib/run-timeline.ts`, `src/components/layout/main-tabs.tsx`, `src/components/run/run-panel.tsx`, `feed-row.tsx`, `actor-badge.tsx`; chat to Run jumps in `src/lib/cross-links.ts` |
| Plan card and receipt (approval UI) | `src/hooks/use-request-approval.tsx`, `src/components/chat/shortage-plan-card.tsx`, `src/components/chat/provenance-note.tsx` (hover on each traced CIS or CIP13), `src/lib/provenance-links.ts`, `src/lib/tooltip-position.ts` (`tooltipShift`), `src/components/chat/approval-receipt.tsx` |
| Web hardening: security headers (CSP `img-src`, `frame-ancestors`, `X-Frame-Options`), https-only source links | `next.config.ts`, `src/lib/safe-url.ts` (`httpsUrl`) |
| Browser e2e (Playwright; offline/stub/live projects) | `e2e/`, `playwright.config.ts`, `e2e/fixtures/mistral-stub.mjs`, `e2e/fixtures/run-agent.mjs` (agent wrapper that writes `.playwright-mcp/e2e-agent.log`), `e2e/lib/forbidden-log-lines.mjs`, `e2e/lib/check-agent-log.mjs`, `e2e/specs/agent-log.guard.spec.ts`, `e2e/scenarios/offline.transition.js`, `e2e/scenarios/stub.smoke.js`, `e2e/scenarios/stub.same-substance.js`, `stub.no-alternative.js`, `stub.other-molecule.js`, `stub.malformed-approval.js`, `stub.empty-alternatives.js`, `stub.marked-note.js`, `stub.cold-load.js`, `stub.run-timeline.js`, `stub.cross-links.js`, `stub.run-incidents.js`, `stub.run-feed.js`, `stub.unsafe-markdown.js`, `live.cases.js`; specs `e2e/specs/timeline-reducer.unit.spec.ts`, `e2e/specs/run-feed.unit.spec.ts`, `e2e/specs/safe-url.unit.spec.ts`, `e2e/specs/signal-kind-text.unit.spec.ts`, `e2e/specs/provenance-links.unit.spec.ts`, `e2e/specs/marks.unit.spec.ts`, `e2e/specs/tooltip-position.unit.spec.ts`, `e2e/specs/security-headers.offline.spec.ts`, `e2e/specs/localhost-hint.offline.spec.ts` |

## Setup & commands

Prereqs: Node >= 20.9 (`.nvmrc` pins 24), pnpm 11 and Socket Firewall (`sfw`), uv >= 0.11 (Python 3.12). No Docker.

- `sfw pnpm install` — web deps, then postinstall `scripts/agent-sync.mjs` runs `uv sync` in `agent/` (and explains a malware-check outage on api.osv.dev).
- `sfw pnpm dev` — web `:3000` + agent `:8123`, both with reload. Local development only: the dev server is readable by DNS rebinding.
- `sfw pnpm demo` — production build, then both servers without reload. Live demos and recordings run on this, never on `pnpm dev`.
- `sfw pnpm lint` — ESLint on the web app (`agent/` is not covered).
- `sfw pnpm test:agent` — pytest in `agent/`; offline, no real key needed (uv's malware-check does need network).
- `sfw pnpm typecheck:agent` — basedpyright on `agent/`, `standard` mode, config in `pyrightconfig.json`.
- `sfw pnpm check` — lint + web types + agent types + pytest; no e2e, no ports.
- `sfw pnpm e2e` — builds the app, starts the Mistral stub (`:8790`), agent and web; runs the `offline` and `stub` projects, then the `agent-log` guard that fails on a forbidden line in the agent log.
- `sfw pnpm e2e:live` — `live` project (`e2e/scenarios/live.smoke.js`, one real model call; `live.cases.js`, the four pinned cases to an approved receipt, a few cents) against a running `sfw pnpm demo` with a real key; the agent log then shows a `model_usage` line.
- Mistral access: the API needs billing activation (pay-as-you-go); free mode only covers Vibe and Studio. Monthly spending cap: 2 USD, set in the console on 2026-11-17; reaching it suspends API access until next month. Per-model rate limits are not published: read them on the console's Limits page. A live check on 2026-11-17 got an answer from `ministral-14b-2512`.
- `sfw pnpm exec playwright install chromium` — once.
- Demo cases (from `agent/`): `uv run python scripts/case_candidates.py` lists real candidate CIS per scenario; `uv run python scripts/validate_cases.py` checks `data/cases.json` and the mapping against the latest snapshot (prints `4 cases OK, N monographs found`, exit 0).
- Collect a BDPM snapshot (from `agent/`): `uv run python scripts/collect_snapshot.py --out ../data/snapshots --source-updated YYYY-MM-DD` (date shown on the BDPM download page). A date that does not advance is refused; `--prune` alone removes snapshots beyond the two newest.
- Binaries: `sfw pnpm exec <bin>`. Python: `uv run`, always from `agent/`.

## Repo rules

- **No displayed figure or identifier comes from the model.** The store (`ShortageStore`, `agent/shortage_store.py`) is the single source of data; the model picks identifiers, code fills in numbers. Figures, CIS/CIP13 codes and the approval note are enforced agent-side by `figure_guard` alone; the web only draws its marks — see `agent/AGENTS.md`.
- **Dated model ids** (`ministral-14b-2512`), never `-latest`. `MISTRAL_API_KEY` is never printed, logged or committed.
- **Strict dependency policy, both sides.** pnpm (`pnpm-workspace.yaml`): 7-day `minimumReleaseAge` strict, `trustPolicy: no-downgrade`, `blockExoticSubdeps`, `strictDepBuilds`, `audit.level: high`. uv (`agent/pyproject.toml`): `exclude-newer = "7 days"`, `no-build`, `malware-check`. A dependency that hits a rule gets an **exact, commented** exception (`trustPolicyExclude`, `allowBuilds`), never a loosened rule.
- Validated at **1280×720**; no mobile work.
- **Conventional Commits**. No pushes.
- Never run grep/glob over `node_modules`.
- **An agent session never leaves the app running.** It does not start `pnpm demo`/`pnpm dev` in the background and walk away; before handing back, it stops the tree with `taskkill /PID <concurrently pid> /T /F` and checks that ports 3000 and 8123 are free. Never kill by process name: `node` and `python` also run the session's MCP servers.

## Conventions

- TypeScript `strict`; alias `@/*` → `./src/*`. Client components start with `"use client"`.
- Tailwind classes composed with `cn()` (`src/lib/utils.ts`); `cpk:` prefix to override CopilotKit components.
- Python: `from __future__ import annotations`, English docstrings, flat imports resolved with `agent/` as the working directory. Details in `agent/AGENTS.md`.
- Tests: pytest under `agent/tests/` (fixtures in `agent/tests/data/`); Playwright specs under `e2e/specs/`, scripted scenarios in `e2e/` (see `e2e/README.md`).

## This is NOT the Next.js you know

This version has breaking changes versus training data: read the relevant guide in `node_modules/next/dist/docs/` before writing Next code, and heed deprecation notices.

`agentRules: false` in `next.config.ts` keeps `next dev` from managing this file.
