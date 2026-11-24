// Analyzing a signal brings the Run tab forward and draws the agents as lanes.
// The stub plays the model, supervisor and subagent alike, in the order of the
// calls (see stub.same-substance.js). Needs the stub stack
// (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const CIS = "65652406";
  const ALTERNATIVE_CIS = "66539322";
  const ALTERNATIVE_NAME = "APREPITANT REDDY PHARMA 125 mg";

  const script = [
    { toolCall: { name: "assess_substitution", args: { cis: CIS } } },
    { toolCall: { name: "get_shortage", args: { cis: CIS } } },
    { toolCall: { name: "list_alternatives", args: { cis: CIS } } },
    {
      toolCall: {
        name: "SubstitutionAssessment",
        args: {
          summary: "The drug is in tension and alternatives of other holders exist.",
          alternative_cis: [ALTERNATIVE_CIS],
        },
      },
    },
    {
      toolCall: {
        name: "request_approval",
        args: {
          cis: CIS,
          note: `Consider ${ALTERNATIVE_NAME} (CIS ${ALTERNATIVE_CIS}), same substance, another holder.`,
          alternative_cis: [ALTERNATIVE_CIS],
        },
      },
    },
    { text: "Done." },
  ];

  const analyze = async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript(script);
    const row = page.locator(`[data-testid="signal-row"][data-cis="${CIS}"]`);
    await h.expectVisible(row);
    await row.getByRole("button", { name: "Analyze" }).first().click();
    await h.expectVisible(h.byId("plan-card"));
  };

  const pharmacistCell = () => page.locator('[data-testid="run-cell"][data-lane="pharmacist"]');

  await h.test("analyzing a signal switches to the Run tab and draws the agents", async () => {
    await analyze();
    h.assertEqual(await h.byId("main-tab-run").getAttribute("aria-selected"), "true", "the Run tab is selected");
    const lanes = await page.locator('[data-testid="run-lane"]').evaluateAll((els) => els.map((e) => e.dataset.lane));
    h.assertEqual(lanes, ["supervisor", "substitution", "code", "pharmacist"], "lanes in order");
    const text = await h.byId("run-panel").innerText();
    h.assert(text.includes("Reads the shortage record"), "plain label");
    h.assert(text.includes("get_shortage"), "technical name under it");
    h.assertEqual(await pharmacistCell().getAttribute("data-status"), "waiting", "waits for you");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    h.assertEqual(await pharmacistCell().getAttribute("data-status"), "ok", "approved");
    h.assert((await h.byId("run-panel").innerText()).includes("Approved 1/1 effects"), "decision text");
  });

  await h.test("the Signals tab comes back on a click, with its rows", async () => {
    await h.byId("main-tab-signals").click();
    h.assertEqual(await h.byId("main-tab-signals").getAttribute("aria-selected"), "true", "the Signals tab is selected");
    await h.expectVisible(h.byId("signals-panel"));
    await h.expectVisible(page.locator(`[data-testid="signal-row"][data-cis="${CIS}"]`));
    h.assertEqual(await h.byId("run-panel").isVisible(), false, "the Run panel is hidden");
    await h.byId("main-tab-run").click();
    await h.expectVisible(h.byId("run-panel"));
    h.assertEqual(await pharmacistCell().getAttribute("data-status"), "ok", "the run is still drawn");
  });

  await h.test("a chat-only run says it had no agent step instead of no run", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript([{ text: "Done." }]);
    await h.sendPrompt("Hello.");
    await h.waitForRunEnd();
    h.assertEqual(await h.byId("main-tab-run").getAttribute("aria-selected"), "true", "the Run tab is selected");
    await h.expectVisible(h.byId("run-no-steps"));
    h.assertEqual(await h.byId("run-empty").count(), 0, "it is not shown as a missing run");
  });
};
