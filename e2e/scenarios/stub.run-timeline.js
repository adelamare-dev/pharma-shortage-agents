// Analyzing a signal brings the Run tab forward and draws the agents' steps as a feed.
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
  // Opens the details of the first step of a lane, or of the row of a lane that only answered in the chat.
  const openFirst = async (selector) => {
    const toggle = page.locator(selector).first().locator('[data-testid="run-cell-toggle"]');
    if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
  };

  await h.test("analyzing a signal switches to the Run tab and draws the agents", async () => {
    await analyze();
    h.assertEqual(await h.byId("main-tab-run").getAttribute("aria-selected"), "true", "the Run tab is selected");
    const lanes = await page
      .locator('[data-testid="run-cell"]')
      .evaluateAll((els) => [...new Set(els.map((e) => e.dataset.lane))].sort());
    h.assertEqual(lanes, ["code", "guard", "pharmacist", "substitution", "supervisor"], "every actor has a step");
    const text = await h.byId("run-panel").innerText();
    h.assert(text.includes("Reads the shortage record"), "plain label");
    const shortage = page.locator('[data-testid="run-cell"]').filter({ hasText: "Reads the shortage record" });
    await shortage.locator('[data-testid="run-cell-toggle"]').click();
    h.assertEqual(
      (await shortage.locator('[data-testid="run-cell-tech"]').innerText()).trim(),
      "get_shortage",
      "technical name in its details",
    );
    h.assert(text.includes("Ranks priority · "), "code lane says how the priority was ranked");
    h.assert(text.includes("Finds same-substance alternatives · "), "code lane says what it found");
    const guard = page.locator('[data-testid="run-cell"][data-lane="guard"]');
    h.assertEqual(await guard.getAttribute("data-status"), "ok", "the guard passed");
    h.assert((await guard.innerText()).includes("figures traced to data"), "the guard says what it traced");
    h.assertEqual(await pharmacistCell().getAttribute("data-status"), "waiting", "waits for you");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    h.assertEqual(await pharmacistCell().getAttribute("data-status"), "ok", "approved");
    // The stub reports 1 token in and 1 out per call: the cost is below the display floor.
    const total = await h.byId("run-total").innerText();
    h.assert(total.includes("< $0.0001"), `run total shows the cost floor: ${total}`);
    await openFirst('[data-testid="run-cell"][data-lane="supervisor"]');
    await openFirst('[data-testid="run-cell"][data-lane="substitution"]');
    const supervisorUsage = await page.locator('[data-testid="lane-usage"][data-lane="supervisor"]').innerText();
    h.assert(supervisorUsage.includes("ministral-14b-2512"), `supervisor usage names the model: ${supervisorUsage}`);
    h.assert(supervisorUsage.includes(" in · "), `supervisor usage shows tokens: ${supervisorUsage}`);
    await h.expectVisible(page.locator('[data-testid="lane-usage"][data-lane="substitution"]'));
    h.assert((await h.byId("run-panel").innerText()).includes("Approved 1/1 effects"), "decision text");
    // The timeline of a nominal run fits the panel without a horizontal scrollbar.
    const widths = await h.byId("run-panel").evaluate((panel) => {
      const scrollers = [panel, ...panel.querySelectorAll("div")].filter(
        (el) => getComputedStyle(el).overflowX !== "visible",
      );
      return scrollers.map((el) => [el.scrollWidth, el.clientWidth]);
    });
    h.assert(widths.length > 0 && widths.every(([scroll, client]) => scroll <= client), `no horizontal scroll: ${JSON.stringify(widths)}`);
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

  await h.test("a wrong figure shows the guard asking again, then marking it", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript([
      { text: "The shortage affects 97% of the stock." },
      { text: "The shortage affects 97% of the stock." },
    ]);
    await h.sendPrompt("How bad is the shortage?");
    await h.waitForRunEnd();
    const statuses = await page
      .locator('[data-testid="run-cell"][data-lane="guard"]')
      .evaluateAll((els) => els.map((e) => e.dataset.status));
    h.assertEqual(statuses, ["retry", "unverified"], "asked again, then marked");
    const text = await h.byId("run-panel").innerText();
    h.assert(text.includes("1 figure(s) not in the data · asked again"), "retry label");
    h.assert(text.includes("1 figure(s) marked unverified"), "marked label");
  });

  await h.test("a chat-only run draws the supervisor with its usage instead of no run", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript([{ text: "Done." }]);
    await h.sendPrompt("Hello.");
    await h.waitForRunEnd();
    h.assertEqual(await h.byId("main-tab-run").getAttribute("aria-selected"), "true", "the Run tab is selected");
    await openFirst('[data-testid="run-model-only"][data-lane="supervisor"]');
    await h.expectVisible(page.locator('[data-testid="lane-usage"][data-lane="supervisor"]'));
    h.assertEqual(await h.byId("run-no-steps").count(), 0, "a model call is a step");
    h.assertEqual(await h.byId("run-empty").count(), 0, "it is not shown as a missing run");
  });
};
