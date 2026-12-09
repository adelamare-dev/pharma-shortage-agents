# Pharma Shortage Agents

> Case study · AI agents for drug-shortage handling, built by a pharmacist · **Demo, not for clinical use.**

An orchestration of AI agents for hospital pharmacies: it detects a drug shortage, prioritizes it in code, and lets a supervisor and sub-agents plan an action the pharmacist approves. Code supplies the figures and the alternatives; a guard badges each figure it recognizes (dollar and euro amounts, percentages, some counts, CIS and CIP13 codes) unless it is written as a tool wrote it, typed by the user, or counted by the code.

This page is written for teams that build pharmacy software, for hospital or community pharmacies, and want to see how an AI agent can sit inside a regulated workflow without being trusted on the numbers.

![The plan card waits for the pharmacist's approval; the run feed on the left shows which step was the model, the code, the figure guard or the pharmacist](media/case-study-plan-approval.png)
*Same-substance alternatives only: the demo never proposes another molecule.*

## The problem

When a drug goes into shortage, someone at the pharmacy has to notice the status change, find what is still available with the same active substance, in the same form and dosage, and tell the prescribers what remains available so they can choose. The first steps are lookups in public databases. What to propose is the pharmacist's call; what to prescribe stays the prescriber's.

The author is a PharmD and was a community pharmacist (2014–2021, then 2023): this demo automates the lookups and leaves the decision where it was.

## How it works

```mermaid
flowchart LR
    S[BDPM snapshots] --> C1[Code: detect and prioritize]
    C1 --> SUP[Supervisor agent]
    SUP --> SUB[Sub-agent: same-substance check]
    SUB --> C2[Code: list the alternatives]
    C2 --> SUP
    SUP --> G[Figure guard: each figure as a tool wrote it, as the user typed it, or counted by code]
    G --> P[Pharmacist approves or rejects]
```

- **Code detects and ranks.** Signals come from the difference between two dated BDPM snapshots; priority is computed in code (`agent/signals.py`, `agent/priority.py`).
- **Agents plan.** The supervisor delegates the check to a sub-agent, which reads the shortage record and asks code for the products with the same active substance, form and dosage (`agent/alternatives.py`). The model picks identifiers; code fills in the numbers.
- **A guard checks the plan.** Before the plan reaches the pharmacist, the figure guard checks each figure it recognizes in the note (dollar and euro amounts, percentages, some counts, CIS and CIP13 codes): a figure passes only when it is written as a tool wrote it, typed by the user, or counted by the code, and a number that merely equals a date or a status in the data backs nothing. A reply with an unmatched figure is retried once, then the figure is badged "unverified". Each CIS or CIP13 traced to the data shows its source on hover: "from <tool> · BDPM <date>".
- **The pharmacist decides.** The plan is a prescriber note with the alternatives found. Nothing is recorded until the pharmacist approves it.

## The four demo cases

Four real BDPM products are pinned in `data/cases.json` and checked against the committed snapshot of 2026-11-17 (`agent/scripts/validate_cases.py`).

| Scenario | Product (CIS) | What the demo does |
|---|---|---|
| Same-substance alternatives available | APREPITANT ARROW 125 mg, gélule (65652406) | Plans a prescriber note listing the available same-substance products; the pharmacist approves or rejects it |
| Shortage where stock would be sought inside the GHT | GEMCITABINE SUN 10 mg/mL, solution pour perfusion (62308535) | The demo has no stock data: the plan escalates to the prescribing team |
| Same substance, but no product with the same form and dosage | FARMORUBICINE 10 mg, poudre pour solution pour perfusion (69608841) | No alternative is proposed: the plan escalates to the prescribing team |
| No other product with this active substance | BILTRICIDE 600 mg, comprimé pelliculé quadrisécable (60996403) | No alternative is proposed: the plan escalates to the prescribing team |

A live scenario plays the four cases end to end on a real model, up to the pharmacist's approval (`e2e/scenarios/live.cases.js`).

## What stays human

- **The decision.** The pharmacist approves or rejects every plan.
- **Clinical judgment.** The demo only lists products with the same active substance. It refuses any alternative of another molecule; choosing one is a prescriber's call.
- **The reference mapping.** The BDPM to European Pharmacopoeia mapping (`data/mapping/bdpm_to_ph_eur.csv`) was written by hand. It has four rows, one per demo case, and `agent/scripts/validate_cases.py` checks each monograph number against the EDQM export.

## Limits

- **Demo, not for clinical use.**
- No patient data: the only inputs are the public BDPM and EDQM files listed under [Data](#data).
- No stock or GHT data: when no alternative is found, the plan escalates.
- The model can phrase an answer differently between runs (see [Known limits](#known-limits)).
- One user on one local machine, with no authentication (see [Security](#security)).

## How it will be evaluated

The protocol is announced before any measurement; no result is published until it has run.

- **Mapping:** precision and recall of the BDPM substance to Ph. Eur. monograph mapping, against a reference set checked by a pharmacist.
- **Abstentions:** how often the agent escalates instead of proposing, and whether each escalation was the right call.
- **Human corrections:** how many plans the pharmacist edits or rejects, and why.

## Credits

This repo started from CopilotKit's Deep Agents Finance ERP showcase (MIT, copyright Atai Barkai, see `LICENSE`), through my extended fork [adelamare-dev/showcase-deep-agents-finance-erp](https://github.com/adelamare-dev/showcase-deep-agents-finance-erp). The figure guard, the approval flow and the e2e harness are kept from that fork; the pharmacy domain, the data layer, the demo cases and the run feed were written for this demo. Data sources and their terms are under [Data](#data).

## Contact

Antoine Delamare, AI Engineer · reliable AI agents for health & pharma. If you build pharmacy software and want an AI feature you can audit before you ship it, I run fixed-scope diagnostics.

- GitHub: [@adelamare-dev](https://github.com/adelamare-dev)
- LinkedIn: [linkedin.com/in/adelamare](https://www.linkedin.com/in/adelamare)
- Book a call: [Calendly](https://calendly.com/antoine-delamare/quick-call/)

## Status

Version 0.11.0. The app starts on a Signals screen listing the prioritised shortage signals of the latest BDPM snapshot, grouped by active substance (`GET /api/shortages/signals` on the agent), with the source notice (BDPM date, licence, "Demo, not for clinical use") under it and under the Run tab; the agent answers in the chat and, for a shortage with same-substance alternatives, assesses the substitution and asks you to approve a plan (a prescriber note) that it then records in memory; with none it escalates to the prescribing team in the same card, and it refuses any alternative of another molecule. A Run tab next to Signals opens when a run starts and draws the last run as a vertical feed, one step per line, each with a pastille for who acts (LLM, Code, Guard, You) and a plain label; a sub-agent's steps nest under the supervisor call that started them. In the chat, each tool call is one line with a View in Run link to its step, and the step waiting for you links back to the plan card. Tool steps show their duration; code, guard and retry steps are instant facts without one. A click on a step opens its technical name and, on an agent's first step, its model calls, tokens and cost (shown on the agent's first step that is not a retry); the header shows the run state (running, waiting for you, done, failed) and the run total (prices in `agent/pricing.py`, sourced and dated). A rate-limited call that is retried shows amber, a failure red. The repo was started from a finance ERP showcase, from which the figure guard, the approval flow and the e2e harness are kept.

**Stack:** Next.js 16 (frontend) + FastAPI / LangGraph (agent, owns the data) + CopilotKit (AI layer) + Mistral models. No database is required.

## Run tab

A run switches the screen from Signals to the Run tab, which draws the last run as a vertical feed: each step says who acts (LLM for the supervisor and the substitution sub-agent, Code for deterministic code, Guard for the figure guard, You for the pharmacist) and what it did in plain words. A click opens a step's technical name and, for an agent, its model calls, tokens and cost; the header shows the run state and the run total, and incidents (a retried rate limit, a failure) show amber or red. The cost is computed on the agent side from the usage counts the API returns, with a dated price table in `agent/pricing.py`; a model without a price shows no cost rather than a guess. The chat's tool lines carry a View in Run button that brings this tab forward on the matching step, outlined in ink until the next click or key press; while the run waits for you, the pharmacist step offers Review the plan, which opens the chat if it is closed and focuses the plan card. While the run waits for you, the supervisor's approval step shows an hourglass and no duration; under `prefers-reduced-motion` nothing animates.

On the plan card, hovering a CIS or CIP13 of the note reads "from <tool> · BDPM <date>", the date of the BDPM publication. The agent's figure guard computes that provenance in Python; the web only draws it.

## Demo cases

Four products are fixed in `data/cases.json` and pinned at the top of the Signals screen with a `demo case` badge, whatever the date window is. The BDPM to Ph. Eur. mapping that ties each substance to its monograph is in `data/mapping/bdpm_to_ph_eur.csv`. To check the cases against the committed snapshot, run from `agent/`:

```bash
uv run python scripts/validate_cases.py
```

## Prerequisites

- [Node.js](https://nodejs.org/) 20.9+ (`.nvmrc` pins 24) and [pnpm](https://pnpm.io/) 11
- [uv](https://docs.astral.sh/uv/) 0.11+ (it provisions Python 3.12 for the agent)
- A Mistral API key (see below)

On Windows, clone to a short path: a deep path pushes files in `agent/.venv` past the 260-character `MAX_PATH` limit and `uv sync` fails.

## Get a Mistral key

1. Sign in to [console.mistral.ai](https://console.mistral.ai/).
2. Open **API Keys** ([console.mistral.ai/api-keys](https://console.mistral.ai/api-keys)), choose **New key**, give it a name and an expiration date, and create it.
3. Copy the key once; it is put in `agent/.env` below and nowhere else.

Creating API keys and calling the API require billing activation (**API pay-as-you-go**) in the Mistral console; free mode only covers Vibe and Studio. Set a monthly spending cap (2 USD is enough for the demo): when it is reached, API access is suspended until the next month. Per-model rate limits are not published; read them on the console's Limits page. The project uses the dated model id `ministral-14b-2512` for every role.

## Quick start

The maintainer's machine wraps every pnpm command with Socket Firewall (`sfw pnpm …`); plain `pnpm` is fine elsewhere.

```bash
pnpm install                          # installs the web app and syncs the agent environment (uv sync)
cp agent/.env.example agent/.env      # then set MISTRAL_API_KEY in agent/.env
pnpm demo                             # builds the web app, then web on :3000 and agent on :8123
```

Open [http://localhost:3000](http://localhost:3000). Use `localhost`: `127.0.0.1:3000` is refused by CORS, and when the Signals panel cannot load off `localhost` it shows a hint naming the localhost URL. The agent refuses to start without `MISTRAL_API_KEY` and names `agent/.env`. Run a live demo or a recording on `pnpm demo`, never on `pnpm dev`: the dev server can be read by a DNS-rebinding page, the agent answers only local hosts, and the production build sends the security headers. `pnpm dev` (hot reload) is for local development only.

## Environment variables

### `agent/.env`

| Variable            | Description                                                                                           |
| ------------------- | ----------------------------------------------------------------------------------------------------- |
| `MISTRAL_API_KEY`   | Mistral API key, required                                                                             |
| `FRONTEND_ORIGIN`   | Browser origin allowed by CORS and by the agent's Origin check (default: `http://localhost:3000`)     |

### `.env` at the repo root (optional)

Copy `.env.example` to `.env` to change a default; the web app works without it.

| Variable            | Description                                                                              |
| ------------------- | ---------------------------------------------------------------------------------------- |
| `REMOTE_ACTION_URL` | Agent URL (default: `http://127.0.0.1:8123/copilotkit/agents/pharma_shortage_agent`)     |
| `COPILOTKIT_TELEMETRY_DISABLED` | CopilotKit telemetry is off by default; set to `false` to opt in             |

## Scripts

| Script             | Description                                          |
| ------------------ | ---------------------------------------------------- |
| `pnpm dev`         | Web (hot reload) and agent (auto-reload) together    |
| `pnpm demo`        | Build, then run web and agent without hot reload     |
| `pnpm build`       | Production build of the web app                      |
| `pnpm lint`        | ESLint (web app only)                                |
| `pnpm typecheck:agent` | Type check of the agent (basedpyright, `agent/`) |
| `pnpm check`       | Lint, both type checks and agent tests (no e2e) |
| `pnpm test:agent`  | Agent tests (pytest, offline)                        |
| `pnpm e2e`         | Browser scenarios, offline, stub and agent-log guard (starts its servers) |
| `pnpm e2e:live`    | Live scenarios against a running `pnpm demo`         |
| `pnpm e2e:build`   | Assemble the scenarios for the Playwright plugin     |

## Tests

- **Agent:** `pnpm test:agent` runs pytest in `agent/`. It makes no model call and needs no real key (`uv` itself needs network access for its malware check).
- **Type checks:** `pnpm typecheck:agent` (basedpyright) and `pnpm typecheck:web` (`tsc`) run alone; `pnpm check` runs them with lint and the agent tests.
- **Browser scenarios:** they live in `e2e/scenarios/` and run under `@playwright/test` or through the Playwright MCP plugin, from one source. `pnpm exec playwright install chromium` once, then `pnpm e2e` builds the web app, starts the Mistral stub, the agent and the web app (ports 8790, 8123 and 3000 must be free) and runs the `offline`, `stub` and `agent-log` projects on the frozen fixture under `e2e/fixtures/` (not `data/snapshots/`); see `e2e/README.md` to regenerate it.

See `e2e/README.md` for the details.

## Security

Dependencies follow a strict policy: a 7-day release cooldown, `trustPolicy: no-downgrade`, no exotic or build-script dependencies, and `pnpm audit` at the `high` level. An exception is always exact and commented; a rule is never loosened.

**Network exposure.** The demo has no authentication: it assumes one user on one machine. Both servers listen on `127.0.0.1` only (`next dev` and `next start` with `-H 127.0.0.1`, the agent with `--host 127.0.0.1`). A page from another site can still make your browser send requests to `localhost`, so two checks refuse them:

- The `/api/copilotkit` route answers 403 to a `Host` other than `localhost`, `127.0.0.1` or `[::1]` (a DNS-rebinding page), 403 to a write whose `Origin` is not the app's own, and 415 to a POST that is not `application/json`.
- The agent answers 403 to any POST whose `Origin` is not `FRONTEND_ORIGIN`.

A local process can still call both servers, and no per-run limit bounds model spend: run the demo on a machine you trust and set a spending cap in the Mistral console.

## Data

Drug availability data comes from the French public medicines database (BDPM, ANSM / base-donnees-publique.medicaments.gouv.fr), published under the Licence Ouverte (Etalab). `data/snapshots/2026-11-17/` holds the snapshot collected on 2026-11-17 (source last updated 2026-11-03).

The file `EXPORT_WEB_CEP.txt` beside it is the unaltered download of the [EDQM Certification Online Database](https://extranet.edqm.eu/publications/recherches_CEP.shtml) (Certificates of Suitability to the monographs of the European Pharmacopoeia), used to check the monograph numbers of the mapping. Source: EDQM, Council of Europe. The EDQM / Council of Europe bears no liability for any consequence arising from this use.

Refresh from `agent/` with `uv run python scripts/collect_snapshot.py --source-updated YYYY-MM-DD`: a collection whose source date does not advance past the latest snapshot's is refused, and `--prune` (alone) removes the snapshots beyond the two newest.

## Known limits

- **Model variance.** The model can phrase an answer differently between runs; the figure guard retries once a reply that cites an unmatched figure, then badges the figure or identifier "unverified".
- **What the figure guard does not catch yet.** It recognizes amounts in dollars or euros, percentages (with a decimal point or comma), counts of a few entities (alternatives, presentations, packs, boxes, units, holders, patients, pharmacies, plus some finance words), and CIS and CIP13 codes, plus any other run of 9 digits or more, judged as an identifier (a phone number written in a note is badged too). A number written in words ("seven") or a duration ("17 days") is not checked. In the other direction, a right figure written in another form than the tool's (`EUR 100` for `EUR100`, `12.5 percent` for `12,5 %`) is badged: when in doubt, the guard marks.
- **Windows only** for the stub stack launcher; validated at 1280x720, no mobile layout.

## When something fails

A failed answer (rate limit, model service error, agent not reachable) is shown above the chat input in plain words, with a **Retry** that runs the assistant again on the same conversation. A model rate limit is retried once automatically per model call.

`pnpm install` fails with "The malware check could not reach api.osv.dev": uv checks every package against OSV before installing it, and the check is on purpose. Nothing was installed. Check your network or proxy (`HTTPS_PROXY`), then run `pnpm install` again (or `pnpm run postinstall` when nothing else changed).
