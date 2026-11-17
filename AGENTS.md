# AGENTS.md — Pharma Shortage Agents

> Repo-specific facts only. Target: under 150 lines.
> Code, comments, commits, README, UI and this file are all in **English**. French regulatory terms are kept as-is: MITM, PUI, GHT, ANSM, BDPM, CIS, CIP.

## Project overview

Private demo repo: an orchestration of AI agents that detects a drug shortage from BDPM snapshots, prioritizes it in code, and lets a supervisor plus sub-agents plan an action the pharmacist approves — the LLM never invents a figure or an alternative. Target audience: a pharma-IT recruiter/CTO, shown locally over a video call. Not a product: **Demo, not for clinical use**.

**Current state:** a verbatim copy of the `showcase-deep-agents-finance-erp` skeleton — modules, agent name (`finance_erp_agent`) and package name (`deep-agents-finance-erp`) are still the base's, and there is no `.git` history yet. The transformation into the pharma demo is specified in `SETUP/` (gitignored): `SETUP/SPEC-rupture-stock-pharma.md` plus task plans under `SETUP/plans/`. When a task renames files, update the paths table below in the same commit.

## Tech stack & key paths

| What | Where |
|---|---|
| Web: Next 16 (App Router), React 19, Tailwind v4, shadcn/radix | `src/app`, `src/components`, `src/hooks`, `src/context`, `src/lib`, `src/types` |
| CopilotKit runtime → agent (only Next route) | `src/app/api/copilotkit/[[...slug]]/route.ts` |
| Brand, suggestions, UI text (single source) | `src/content/brand.ts`, `src/content/ui-text.ts` |
| Snapshot client + context | `src/lib/erp-api.ts`, `src/context/erp-context.tsx` |
| Agent: FastAPI + LangGraph on `:8123` | `agent/main.py`, `agent/agent.py` (`finance_erp_agent`) |
| Agent data (seed, store, datasets, routes) | `agent/erp_seed.py`, `agent/erp_store.py`, `agent/erp_datasets.py`, `agent/erp_api.py` |
| Prompts, tools, subagents, models, guards | `agent/prompts.py`, `tools.py`, `frontend_tools.py`, `isolated_subagents.py`, `models.py`, `figure_guard*.py`, `origin_guard.py` |
| Figure guard, web mirror + shared cases | `src/lib/figure-guard.ts`, `agent/tests/data/figure_cases.json` |
| Browser e2e (Playwright; offline/stub/live projects) | `e2e/`, `playwright.config.ts`, `e2e/fixtures/mistral-stub.mjs` |
| Postgres archive (not wired; slated for deletion) | `templates/postgres/` |
| Spec & plans (gitignored, cite nothing from it) | `SETUP/` |

## Setup & commands

Prereqs: Node >= 20.9 (`.nvmrc` pins 24), pnpm 11, uv >= 0.11 (Python 3.12). No Docker.

- `pnpm install` — web deps, then postinstall `scripts/agent-sync.mjs` runs `uv sync` in `agent/` (and explains a malware-check outage on api.osv.dev).
- `pnpm dev` — web `:3000` + agent `:8123`, both with reload.
- `pnpm demo` — production build, then both servers without reload.
- `pnpm lint` — ESLint on the web app (`agent/` is not covered).
- `pnpm test:agent` — pytest in `agent/`; offline, no real key needed (uv's malware-check does need network).
- `pnpm e2e` — builds the app, starts the Mistral stub (`:8790`), agent and web; runs the `offline` and `stub` projects.
- `pnpm e2e:live` — `live` project against a running `pnpm demo` with a real key.
- `pnpm exec playwright install chromium` — once.
- Binaries: `pnpm exec <bin>` — never `npm`/`npx`/`yarn`/`bun`. Python: `uv run`, always from `agent/`.

## Repo rules

- **No displayed figure or identifier comes from the model.** The store (today `ErpStore`, `agent/erp_store.py`) is the single source of data; the model picks identifiers, code fills in numbers. Enforced agent-side by `figure_guard` — see `agent/AGENTS.md`.
- **No spec or plan identifier** ("ticket", task numbers, step labels) in code, names, comments or printed messages.
- **Dated model ids** (`ministral-14b-2512`), never `-latest`. `MISTRAL_API_KEY` is never printed, logged or committed.
- **Strict dependency policy, both sides.** pnpm (`pnpm-workspace.yaml`): 7-day `minimumReleaseAge` strict, `trustPolicy: no-downgrade`, `blockExoticSubdeps`, `strictDepBuilds`, `audit.level: high`. uv (`agent/pyproject.toml`): `exclude-newer = "7 days"`, `no-build`, `malware-check`. A dependency that hits a rule gets an **exact, commented** exception (`trustPolicyExclude`, `allowBuilds`), never a loosened rule.
- Validated at **1280×720**; no mobile work.
- **Conventional Commits**, no AI attribution. No pushes. No `--force`/`--hard`, no deletion beyond what the task produces.
- Machine has 7.65 GB RAM: at most two parallel sub-agents at a time; never run grep/glob over `node_modules`.

## Conventions

- TypeScript `strict`; alias `@/*` → `./src/*`. Client components start with `"use client"`.
- Tailwind classes composed with `cn()` (`src/lib/utils.ts`); `cpk:` prefix to override CopilotKit components.
- Python: `from __future__ import annotations`, English docstrings, flat imports resolved with `agent/` as the working directory. Details in `agent/AGENTS.md`.
- Tests: pytest under `agent/tests/` (fixtures in `agent/tests/data/`); Playwright specs under `e2e/specs/`, scripted scenarios in `e2e/` (see `e2e/README.md`).

## Working principles

1. **Think before coding.** State assumptions explicitly; if several interpretations exist, present them — don't pick silently. If a simpler approach exists, say so. If unclear, stop and ask.
2. **Simplicity first.** No features beyond what was asked, no abstractions for single-use code, no speculative configurability, no error handling for impossible cases. If 200 lines could be 50, rewrite.
3. **Surgical changes.** Don't touch adjacent code, comments or formatting. Match existing style even if you'd do it differently. Unrelated dead code: mention it, don't delete it.
4. **Goal-driven execution.** Turn tasks into verifiable goals with explicit success criteria; for multi-step work, a numbered plan with a verify step each; loop until the criteria are met.

## Meta — keep this file alive

- A stale rule is deleted, not left in place. Missing durable context gets added; wrong abstractions get corrected.
- Update only when the change is durable or recurrent, and never without explicit user confirmation.
- Above 150 lines, condense before adding (Meta > Working Principles > Commands > Conventions > Overview).
