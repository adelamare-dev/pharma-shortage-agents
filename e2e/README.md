# End-to-end scenarios

Scenarios are plain JavaScript files with two runners over one source: `@playwright/test` (`sfw pnpm e2e`, `sfw pnpm e2e:live`) and the Playwright MCP plugin (`browser_run_code_unsafe`).

```
playwright.config.ts           projects offline / stub / live / agent-log, and the stub stack as webServer
e2e/
  build.mjs                    pnpm e2e:build (plugin files)
  playwright.live.config.ts    the live project only, no webServer
  lib/helpers.js               (page) => helpers, one expression
  lib/load-scenario.mjs        assembles helpers + one scenario (used by build.mjs and the spec)
  lib/forbidden-log-lines.mjs  the substrings the agent log must not hold
  lib/check-agent-log.mjs      checks a log file against those substrings (CLI)
  fixtures/run-agent.mjs       starts the agent and copies its output to the log file
  scenarios/<group>.<name>.js  async (page, h) => { ... }, one expression
  specs/scenarios.spec.ts      one test per scenario file
```

## Run with `@playwright/test`

On the maintainer's machine every pnpm command runs through Socket Firewall (`sfw pnpm …`).

- `sfw pnpm e2e` builds the web app, starts the stub stack (stub, agent, web) and runs the `offline`, `stub` and `agent-log` projects. The runner starts and stops the servers; ports 8790, 8123 and 3000 must be free (`reuseExistingServer` is off).
- The agent runs through `fixtures/run-agent.mjs`, which truncates `.playwright-mcp/e2e-agent.log` at start and copies the agent's stdout and stderr into it; stopping the runner stops the agent's whole process tree. Once `offline` and `stub` are done, the `agent-log` project (`specs/agent-log.guard.spec.ts`, test `guard.agent log holds no forbidden line`) reads that file and fails when it is missing, empty, or holds a line containing one of the substrings in `FORBIDDEN_LOG_LINES` (`lib/forbidden-log-lines.mjs`, today `Deserializing unregistered type` and `Blocked deserialization of`: the first is LangGraph's warning without an allowlist, the second the one with an allowlist when a type is missing from it); the message quotes each offending line with its number. To add a pattern, add a string to that list.
- One scenario: `sfw pnpm e2e -g stub.smoke` (pnpm appends the arguments to `playwright test`; the build still runs first).
- `sfw pnpm e2e:live` runs the `live` project against a `sfw pnpm demo` you started yourself with a real `MISTRAL_API_KEY`; it starts no server. Live runs need Mistral's "API pay-as-you-go": free mode is held to low request limits, so most runs end on a 429.
- Each test logs `<name>: n/n cases passed` and fails when a case fails, with the failed cases in the error. A `live.*` test also prints one line `live-result <JSON>` before it can fail.
- First time on a machine: `sfw pnpm exec playwright install chromium`.
- `E2E_ONLY="3,5"` plays only those entries of a scenario that declares `const ONLY = null;`; `sfw pnpm e2e:build --only=<indices>` is the build-time form for the plugin path.

## Run a scenario with the plugin

1. `sfw pnpm e2e:build` writes `.playwright-mcp/scenarios/<group>.<name>.js` (gitignored). `sfw pnpm e2e:build live` builds only the names containing `live`.
2. Start the servers it needs, check ports 3000 and 8123 are free first.
3. Call `browser_run_code_unsafe` with `filename: ".playwright-mcp/scenarios/stub.smoke.js"`.
4. Read the result: `{ passed, failed: [], cases: [...] }`. Any failed case makes the call throw.
5. Stop what you started. Run one scenario at a time: the browser is shared.

| Group | Servers |
|---|---|
| `offline` | `sfw pnpm demo`. No model is called and no message is sent, so any key value works. |
| `live` | `sfw pnpm demo` with a real `MISTRAL_API_KEY` in `agent/.env` |
| `stub` | The stub stack, below. No credit is spent and no real key is needed. |

## The data the e2e suite runs on

The agent does not read `data/snapshots/` during e2e. `stack.mjs` and `playwright.config.ts` point it at a small frozen copy through `SNAPSHOT_ROOT=e2e/fixtures/snapshots` and `CASES_FILE=e2e/fixtures/cases.json`, so the suite no longer changes when a new BDPM snapshot is collected. The fixture holds two dated snapshots, `2026-11-17` and `2026-11-24`: the same lines cut from a real snapshot (the demo cases, the alternative the stubs cite, a foreign CIS, every CIS sharing an active substance with them and every member of their generic groups), where the newer one moves one line from status 2 to status 1 and drops one line, so the Signals panel has a status change and a removal to show. Files are kept as bytes (cp1252, CRLF; `.gitattributes` marks them `-text`), and `cases.json` is a copy of `data/cases.json`.

Regenerate it (from `agent/`, with the source snapshot still on disk) with `uv run python scripts/build_e2e_fixture.py --source ../data/snapshots/2026-11-17 --out ../e2e/fixtures/snapshots --cases ../data/cases.json`. It prints `kept N CIS, changed <cis>/<cip13>, removed <cis>/<cip13>`; the output is deterministic.

## The stub stack

`fixtures/mistral-stub.mjs` imitates the Mistral chat completions API (streamed or not). The agent talks to it because `langchain-mistralai` reads `MISTRAL_BASE_URL`; nothing in the shipped code knows about it.

```
sfw pnpm build                                              # the web app is started with `sfw pnpm start`
nohup node e2e/fixtures/stack.mjs --logs <dir> > <dir>/stack.out 2>&1 &
# wait for "stack ready" in stack.out, run the scenario, then:
node e2e/fixtures/stack.mjs stop
```

`stack.mjs` starts the stub (`:8790`, `STUB_PORT` to change it, and keep `STUB_URL` in `lib/helpers.js` in step), then the agent with `MISTRAL_BASE_URL` pointing at the stub and a fake key, then the web app. It refuses to start when 8790, 8123 or 3000 is taken. `stop` kills the whole tree it started. The launcher is Windows only: it stops processes with `taskkill`. `sfw pnpm e2e` does not use it: the runner starts the same three servers itself. Without `--allow-agent-exit` the launcher brings the whole stack down when the agent exits.

Each start truncates the logs in `<dir>`, so `agent.log` holds one run. `node e2e/lib/check-agent-log.mjs <dir>/agent.log` checks it against the same forbidden lines as `sfw pnpm e2e` (exit 0 clean, 1 forbidden lines, 2 file missing or empty); it works on any log, for instance a `sfw pnpm demo` log.

A scenario scripts the model with `h.stubScript([...])`. Each model call takes the next step; an empty queue answers 500. Steps:

| Step | Effect |
|---|---|
| `{ text }` | a streamed text answer |
| `{ toolCall: { name, args } }` | a streamed tool call; `args` is an object |
| `{ toolCalls: [{ name, args }, …] }` | several tool calls in one assistant message |
| `{ text, toolCall }` | both, text first |
| `{ status: 429, retryAfter: 2, message }` | an HTTP error with an optional `Retry-After` (seconds); without it the agent waits 2 s before its one retry |
| any step with `delayMs: 3000` | the stub waits that long before it answers |
| any answer step with `hold: true` | the stream stays open after its first chunk until `h.stubRelease()` |

`h.stubReset()` empties the queue and the request log; `h.stubRequests()` lists what the agent sent.

## Scenarios and specs

`offline.signals.js` needs no model: it first opens every closed `signal-group` (the panel groups signals by active substance, a group starting closed unless it holds a demo case), checks the `signal-group` count and the `signals-count` header against `h.signals()`, then compares the `signal-row` count on screen (the Analyze button appears only on non-removed status 1 and 2 rows, so buttons are not counted) with `h.signals()` (the default `GET /api/shortages/signals`), checks that the four products of `data/cases.json` are listed with the `demo case` badge (`data-demo-case="true"`) and an Analyze button, and checks the source footer and that it sits clear of the chat sidebar and inside 1280x720, then that the Run tab shows that same single footer, in view and below the run panel.

`offline.transition.js` needs no model: it takes the one served signal that went from status 2 to status 1 between the two fixture snapshots (it fails with a clear message when there is not exactly one), opens its `signal-group` if closed, and checks that its `signal-row` reads `Tension → Shortage`.

`stub.smoke.js` loads the app, checks the `signals-panel` is shown, scripts one `Ready.` answer, sends a prompt and checks the chat shows it.

`stub.same-substance.js` clicks Analyze on the pinned `same_substance` case (CIS 65652406, hard-coded because scenarios cannot read files; the first case checks it is still a pinned demo case) and scripts the queue in call order: supervisor `assess_substitution`, the subagent's `get_shortage`, `list_alternatives` and `SubstitutionAssessment` (its structured answer, a tool call named after the schema), supervisor `request_approval` (its note cites an alternative CIS taken from the e2e fixture), then `Done.`. It checks the `plan-card` with one `plan-effect`, no subagent step listed in the chat, and no note before the answer (`h.notes()`, from `GET /api/shortages/notes`); `Approve selected` then leaves an `approval-receipt` with `data-outcome="approved"` and exactly one stored note. A second case finds the `provenance-mark` carrying `data-source="list_alternatives"` that holds the alternative CIS, checks its `provenance-tooltip` is hidden at rest, then hovers and (after moving the mouse away) focuses the mark and checks the tooltip shows and reads `from list_alternatives · BDPM 2026-11-10`, the fixture's publication date, not its 2026-11-24 collection date. It then pushes every provenance mark to the start, the middle and the end of its line and checks, on hover and on focus, that the tooltip stays inside the chat scroller and the 1280 px window. A third case rejects the plan and checks nothing is stored. A fourth writes `about 2% of sites` in a note whose case has status 2: the card shows `2%` and exactly one `provenance-mark`, the alternative CIS, since only identifiers are traced.

`stub.no-alternative.js` analyzes the pinned `no_alternative` case (CIS 60996403): the stub calls `request_approval` with an empty `alternative_cis`; the `plan-card` shows the `plan-escalation` badge and the fixed escalation text, and approval leaves an `approved` receipt and a stored note that starts with that text. `stub.other-molecule.js` sends `Propose another molecule for CIS <cis>.` and the stub names an alternative of another active substance (CIS 61673890 from the e2e fixture) in `alternative_cis`: the receipt is `data-outcome="refused"`, no `plan-card` appears and the notes are unchanged. Its third case writes an invented CIS glued to text in the note (`CIS12345678`): the figure guard sends the note back once, then marks it, and the approval tool refuses it with the same receipt.

`stub.malformed-approval.js` plays the `no_alternative` case and, before `Approve selected`, installs a `page.route` on `**/api/copilotkit**` that rewrites `effectIds` in the resume request (also inside JSON-encoded strings) to an unshown id, a repeated id and a non-string; each case expects `data-outcome="rejected"`, the reason in the receipt text and `h.notes()` unchanged; it counts the rewrites it applies and fails when none touched the resume request.

`stub.empty-alternatives.js` scripts the supervisor alone: `request_approval` with an empty `alternative_cis` on the `same_substance` case; the `plan-card` shows the code-written sentence listing the store alternatives, among them CIS 66539322, no escalation badge, and after approval `h.notes()` holds `alternativeCis` with it.

`stub.marked-note.js` scripts `request_approval` with a note that already holds `⟦unverified:42%⟧`: the `plan-card` shows one `unverified-figure` badge and no raw brackets, and approval stays possible. A second case writes an invented CIP13 glued to text (`CIP13x3400999999999`): the guard marks it after one retry and the card shows exactly one badge holding it. Twelve more cases play a mark the model wrote itself, with a body that used to break the badge link (a trailing backslash, a blank line, a backslash then a link, an autolink, a raw HTML link) or that the escaping must keep literal (two dollar signs), once in the plan card and once in the chat: each scope shows exactly one badge, no `⟦`, no raw `#unverified-figure` and no link injected by the body. Fourteen more cases play a mark where Markdown would not read it as text, each in the plan card and in the chat: inside inline code, inside a code block, after `!`, after a backslash, inside a link the model wrote, inside an image alt (no `img` is drawn) and an empty mark; each scope shows exactly one badge, and the empty mark's badge says `unverified`.

`stub.cold-load.js` holds the `/api/copilotkit/info` answer back for 4 s, clicks Analyze on the pinned `same_substance` case as soon as its row shows, and expects the user message and the `plan-card` in the chat (Analyze stays disabled until the runtime has registered the agent).
`stub.run-timeline.js` plays the `same_substance` script of `stub.same-substance.js`: Analyze switches to the Run tab (`main-tab-run` selected), the feed has a `run-cell` for each of the supervisor, substitution, code, guard and pharmacist lanes, cells show a plain label and keep the tool name in their details (`run-cell-toggle`, then `run-cell-tech`), the pharmacist cell is `waiting` at the plan card and `ok` with `Approved 1/1 effects` after approval, the code lane says how the priority was ranked, the guard cell is `ok` (`figures traced to data`), the run panel has no horizontal scroll at 1280x720, the run total (`run-total`, below `< $0.0001`: the stub reports 1 token in and 1 out per call) and the supervisor and substitution lane usage (`lane-usage`, with the model id, in the details of each lane's first step that is not a retry) show, and the Signals tab comes back on a click with its rows. A further case sends two wrong text replies: the guard lane shows a `retry` then an `unverified` cell. The last case sends a free-text prompt answered by text only: the Run tab comes forward and shows a `run-model-only` supervisor row whose details hold its usage, not `run-no-steps` nor `run-empty`. `stub.cold-load.js` also checks that the Run tab of a fresh page shows `run-empty`.

`stub.cross-links.js` plays the `stub.run-timeline.js` script: `view-in-run` on a tool card from Signals brings the Run tab forward on exactly one `run-cell` with `data-focused="true"` (the delegated substitution step), and a step scrolled out of a long feed comes back below the sticky run header; with the chat closed by its `copilot-close-button`, `review-plan` on the waiting pharmacist cell reopens the chat (`copilot-sidebar` no longer `aria-hidden`) and gives the focus to the last `plan-card`; the chat lists no `subagent-step` and the structured answer is not a step; after a second run, `view-in-run` on a card of the first run still switches to Run but highlights nothing; the highlighted step's `run-cell-toggle` takes the focus and the highlight is gone after the next click; the focused `plan-card` shows a ring (non-empty `box-shadow`); no cross-link case logs a console error.

`stub.run-incidents.js` scripts a 429 with `retryAfter: 1` then `Done.`: the supervisor lane shows a `retry` cell reading `retried after 1 s`, the run ends with no `error` cell, no `run-error-banner` and `run-state` at `done`. A second case scripts two 429s (the agent retries a call once): a cell turns `error`, `run-error-banner` shows, the panel names the failure (`Failed`), `run-state` is `failed` and one `error` cell reads `Failed`.

`stub.run-feed.js` plays the `stub.run-timeline.js` script after a 429: the long run fits the Run panel with no horizontal scroll and every `run-cell-label` on two lines at most; `run-state` goes from `waiting` at the plan card to `done` after approval, with one supervisor `Asks you to approve the plan` step; substitution steps have `data-depth="1"` and `data-actor="llm"`, code steps `data-actor="code"`, the guard `guard`, the pharmacist `you` with no `run-cell-toggle`; a step's details open on a click and on `Enter` (`aria-expanded`, `run-cell-tech`, `lane-usage`) and close on a second click; no technical name is on screen before a toggle is opened; `run-state` has `role="status"`; while the run waits, the supervisor approval step has no `run-cell-duration` and shows an hourglass in place of the spinner; a new run, and the Run tab coming back after steps arrived on Signals, leave the feed at its end (a 420 px high window makes it scroll); under `prefers-reduced-motion` the chat cards have no animation. The agent log line `Mistral answered 429` is expected and not a forbidden line.

`stub.unsafe-markdown.js` scripts model markdown holding a `javascript:` link and an `<img onerror>` for the `same_substance` case: the chat and the plan card note show neither a `javascript:` link nor an event handler, and no dialog opens.
`live.cases.js` plays the four pinned cases of `data/cases.json` (CIS 65652406, 62308535, 69608841, 60996403) on a real model, one case each: Analyze, wait for `plan-card` (120 s), no `run-error-banner` and at least one guard `run-cell`, `plan-escalation` shown for the three cases with no known alternative and absent for 65652406, `Approve selected`, then an `approval-receipt` with `data-outcome="approved"`, `run-state` at `done` and a `run-total` with a `$0.dddd` cost and no `<`. Each case logs a `live-case` line (case, escalation flag, guard statuses, run total, the texts of the card's `unverified-figure` badges and the card's text, with no assertion on them: each badge is read by hand against the tool outputs) and returns it, so `live-result` carries it. It costs a few cents; `sfw pnpm e2e:live` plays it after `live.smoke.js`.

Specs whose titles start `offline.` need no model: `specs/agent-sync.unit.spec.ts` checks the message `scripts/agent-sync.mjs` prints when the install-time malware check cannot reach api.osv.dev; `specs/request-guard.unit.spec.ts` checks the runtime route's Host, Origin and Content-Type rules and the `-H 127.0.0.1` flags; `specs/signal-kind-text.unit.spec.ts` checks the kind text of a signal row (a status change reads `Tension → Shortage`, a removed row names its last status); `specs/safe-url.unit.spec.ts` checks that `httpsUrl` keeps only `https:` URLs; `specs/tooltip-position.unit.spec.ts` checks the clamp that keeps a tooltip between two edges; `specs/provenance-links.unit.spec.ts` checks that the plan note links each whole-token figure outside the marks (which it copies as they are), escapes regex characters and ignores every link the model wrote; `specs/marks.unit.spec.ts` checks that `protectMarks` swaps each mark for one private-use character and that the `remarkMarks` plugin turns it back into a badge link in text, code, html, link and image nodes, never nesting a badge in a link; `specs/timeline-reducer.unit.spec.ts` checks the pure run-timeline reducer (resume, failures, durations, columns, usage and run cost); `specs/security-headers.offline.spec.ts` checks the CSP and `X-Frame-Options` headers on the running app and that the policy raises no console violation on the Signals screen; `specs/localhost-hint.offline.spec.ts` checks that the Signals alert names the localhost URL when the app is opened on 127.0.0.1 and stays silent on localhost; `specs/request-guard.offline.spec.ts` sends a `text/plain` run (415), a foreign-Origin run (403) and a foreign-Origin agent reset (403) to the running stack.

## Helpers

- A scenario is one async expression `async (page, h) => { ... }`: no `import`, no `require` (the loader drops a trailing semicolon).
- Everything comes from `h`: `open`, `visit`, `resetDemo`, `signals`, `sendPrompt`, `waitForRunEnd`, `chatText` (the only way to read the chat; `h.chatText(skip)` leaves out the selectors in `skip`), `test`, `assert`, `assertEqual`, `expectVisible`, `byId`, and for the stub `stubScript`, `stubRelease`, `stubReset`, `stubRequests`.
- `h.resetDemo()` resets through `POST /api/shortages/reset` and reloads the page.
