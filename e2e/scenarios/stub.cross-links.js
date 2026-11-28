// The chat and the Run tab point at each other: a tool card in the chat opens its
// step in the feed, and the step waiting for the pharmacist opens the plan card.
// Uses the same stub script as stub.run-timeline.js. Needs the stub stack
// (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const CIS = "65652406";
  const ALTERNATIVE_CIS = "66539322";
  const ALTERNATIVE_NAME = "APREPITANT REDDY PHARMA 125 mg";

  // Cross-link cases must not log a console error.
  const consoleErrors = [];
  page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });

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

  await h.test("View in Run brings the Run tab forward on the step", async () => {
    await analyze();
    await h.byId("main-tab-signals").click();
    await h.byId("view-in-run").first().click();
    h.assertEqual(await h.byId("main-tab-run").getAttribute("aria-selected"), "true", "Run is selected");
    const focused = page.locator('[data-testid="run-cell"][data-focused="true"]');
    h.assertEqual(await focused.count(), 1, "one step is highlighted");
    h.assert((await focused.innerText()).includes("Delegates the substitution check"), "the delegated step");
    await h.expectVisible(focused);
    // The toggle of the step takes the keyboard focus.
    h.assert(
      await focused.locator('[data-testid="run-cell-toggle"]').evaluate((el) => el === document.activeElement),
      "the step toggle has the focus",
    );
    // The next click drops the highlight.
    await h.byId("run-state").click();
    await page.waitForTimeout(200);
    h.assertEqual(await focused.count(), 0, "the highlight is gone after the next click");
  });

  await h.test("View in Run on a step scrolled out of view shows it below the sticky header", async () => {
    await analyze();
    // Open every step's details so the feed is taller than the panel, then read its end.
    const toggles = page.locator('[data-testid="run-cell-toggle"]');
    for (let i = 0; i < (await toggles.count()); i++) await toggles.nth(i).click();
    const panel = h.byId("run-panel");
    await panel.evaluate((el) => { el.scrollTop = el.scrollHeight; });
    h.assert(await panel.evaluate((el) => el.scrollTop > 100), "the feed scrolls");
    await h.byId("view-in-run").first().click();
    await page.waitForTimeout(300);
    const header = await h.byId("run-state").evaluate((el) => el.parentElement.getBoundingClientRect().bottom);
    const top = await page.locator('[data-testid="run-cell"][data-focused="true"]').evaluate((el) => el.getBoundingClientRect().top);
    h.assert(top >= header - 1, `the step is below the header: step top ${top}, header bottom ${header}`);
  });

  await h.test("Review the plan opens the chat on the plan card", async () => {
    await analyze();
    // Close the chat with the close button of its header, as a user would.
    await h.byId("copilot-close-button").click();
    const closed = async () => (await h.byId("copilot-sidebar").getAttribute("aria-hidden")) === "true";
    for (let i = 0; i < 20 && !(await closed()); i++) await page.waitForTimeout(250);
    h.assert(await closed(), "the chat is closed");
    await h.byId("review-plan").click();
    for (let i = 0; i < 20 && (await closed()); i++) await page.waitForTimeout(250);
    h.assert(!(await closed()), "the chat is open again");
    await h.expectVisible(h.byId("plan-card"));
    h.assert(await h.byId("plan-card").last().evaluate((el) => el === document.activeElement), "the plan card has the focus");
    const shadow = await h.byId("plan-card").last().evaluate((el) => getComputedStyle(el).boxShadow);
    h.assert(shadow !== "none", `the focused plan card shows a ring: ${shadow}`);
  });

  await h.test("the chat no longer lists subagent steps", async () => {
    await analyze();
    h.assertEqual(await h.byId("subagent-step").count(), 0, "no step list in the chat");
    h.assert(!(await h.byId("run-panel").innerText()).includes("Substitution assessment"), "the structured answer is not a step");
  });

  await h.test("View in Run from an earlier run switches tab without a highlight", async () => {
    await analyze();
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    await h.stubScript([{ text: "Done." }]);
    await h.sendPrompt("Hello.");
    await h.waitForRunEnd();
    await h.byId("main-tab-signals").click();
    await h.byId("view-in-run").first().click();
    h.assertEqual(await h.byId("main-tab-run").getAttribute("aria-selected"), "true", "Run is selected");
    h.assertEqual(await page.locator('[data-testid="run-cell"][data-focused="true"]').count(), 0, "no stale highlight");
  });

  await h.test("no cross-link case logged a console error", async () => {
    h.assertEqual(consoleErrors, [], "console errors");
  });
};
