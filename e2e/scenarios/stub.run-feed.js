// A long run, a rate-limited call included, is drawn as a vertical feed that
// fits the Run panel: who acts on each step, its plain label, and the details
// on demand. The stub plays the model (see stub.same-substance.js). Needs the
// stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const CIS = "65652406";
  const ALTERNATIVE_CIS = "66539322";
  const ALTERNATIVE_NAME = "APREPITANT REDDY PHARMA 125 mg";

  const script = [
    { status: 429, retryAfter: 1 },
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

  await h.test("a long run fits the panel width and every label stays short", async () => {
    await analyze();
    const widths = await h.byId("run-panel").evaluate((panel) => {
      const scrollers = [panel, ...panel.querySelectorAll("div")].filter(
        (el) => getComputedStyle(el).overflowX !== "visible",
      );
      return scrollers.map((el) => [el.scrollWidth, el.clientWidth]);
    });
    h.assert(widths.every(([scroll, client]) => scroll <= client), `no horizontal scroll: ${JSON.stringify(widths)}`);
    const lines = await page.locator('[data-testid="run-cell-label"]').evaluateAll((els) =>
      els.map((el) => el.getBoundingClientRect().height / parseFloat(getComputedStyle(el).lineHeight)));
    h.assert(lines.length >= 8, `a long run: ${lines.length} labels`);
    h.assert(lines.every((n) => n <= 2.05), `each label on two lines at most: ${JSON.stringify(lines)}`);
  });

  const cell = (selector) => page.locator(`[data-testid="run-cell"]${selector}`);
  const runStateOf = () => h.byId("run-state").getAttribute("data-state");

  await h.test("the header follows the run", async () => {
    await analyze();
    h.assertEqual(await runStateOf(), "waiting", "waits for you on the plan card");
    h.assertEqual(await h.byId("run-state").getAttribute("role"), "status", "the run state is a live region");
    // The approval request measures the pharmacist's wait: no duration, an hourglass instead of the spinner.
    const approval = cell('[data-lane="supervisor"]').filter({ hasText: "Asks you to approve the plan" });
    h.assertEqual(await approval.locator('[data-testid="run-cell-duration"]').count(), 0, "no duration while waiting");
    h.assertEqual(await approval.locator("svg.lucide-hourglass").count(), 1, "an hourglass while waiting");
    h.assertEqual(await approval.locator("svg.lucide-loader-circle").count(), 0, "no running indicator while waiting");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    h.assertEqual(await runStateOf(), "done", "done after the approval");
    h.assertEqual(
      await cell('[data-lane="supervisor"]').filter({ hasText: "Asks you to approve the plan" }).count(),
      1,
      "the resumed run does not repeat the approval request",
    );
    await h.expectVisible(h.byId("run-total"));
    const doneApproval = cell('[data-lane="supervisor"]').filter({ hasText: "Asks you to approve the plan" });
    h.assertEqual(await doneApproval.locator('[data-testid="run-cell-duration"]').count(), 0, "no duration once the run is done");
  });

  await h.test("subagent steps nest and code steps are actors of their own", async () => {
    await analyze();
    const attrs = (selector, name) => cell(selector).evaluateAll((els, n) => els.map((e) => e.getAttribute(n)), name);
    const substitution = await attrs('[data-lane="substitution"]', "data-depth");
    h.assert(substitution.length > 0 && substitution.every((d) => d === "1"), `subagent steps nest: ${substitution}`);
    const substitutionActors = await attrs('[data-lane="substitution"]', "data-actor");
    h.assert(substitutionActors.every((a) => a === "llm"), `the subagent is an LLM: ${substitutionActors}`);
    const code = await attrs('[data-lane="code"]', "data-actor");
    h.assert(code.length > 0 && code.every((a) => a === "code"), `code steps: ${code}`);
    h.assertEqual(await cell('[data-lane="guard"]').first().getAttribute("data-actor"), "guard", "the guard");
    const pharmacist = cell('[data-lane="pharmacist"]');
    h.assertEqual(await pharmacist.getAttribute("data-actor"), "you", "the pharmacist is you");
    h.assertEqual(await pharmacist.locator('[data-testid="run-cell-toggle"]').count(), 0, "no details for you");
  });

  await h.test("details open on click and on the keyboard", async () => {
    await analyze();
    const shortage = cell("").filter({ hasText: "Reads the shortage record" });
    const detail = shortage.locator('[data-testid="run-cell-detail"]');
    const toggle = shortage.locator('[data-testid="run-cell-toggle"]');
    h.assertEqual(await detail.isVisible(), false, "hidden at rest");
    await toggle.click();
    h.assertEqual(await toggle.getAttribute("aria-expanded"), "true", "expanded");
    h.assertEqual((await shortage.locator('[data-testid="run-cell-tech"]').innerText()).trim(), "get_shortage", "technical name");
    await toggle.click();
    h.assertEqual(await detail.isVisible(), false, "a second click hides it");
    // The usage of the supervisor sits on its first step that is not the retry.
    const retried = cell('[data-lane="supervisor"][data-status="retry"]');
    h.assertEqual(await retried.count(), 1, "the 429 left one retry step");
    h.assertEqual(await retried.locator('[data-testid="lane-usage"]').count(), 0, "no usage on the retry step");
    await cell('[data-lane="supervisor"]:not([data-status="retry"])').first().locator('[data-testid="run-cell-toggle"]').focus();
    await page.keyboard.press("Enter");
    const usage = page.locator('[data-testid="lane-usage"][data-lane="supervisor"]');
    await h.expectVisible(usage);
    const text = await usage.innerText();
    h.assert(text.includes("ministral-14b-2512") && text.includes(" in · "), `supervisor usage: ${text}`);
  });

  await h.test("technical names are not on screen by default", async () => {
    await analyze();
    h.assert(!(await h.byId("run-panel").innerText()).includes("get_shortage"), "no technical name at rest");
  });

  const atEnd = () => h.byId("run-panel").evaluate((el) => el.scrollHeight - el.scrollTop - el.clientHeight);

  await h.test("a new run follows the feed again after the reader scrolled up", async () => {
    await analyze();
    // A short window makes the feed taller than the panel.
    await page.setViewportSize({ width: 1280, height: 420 });
    await page.waitForTimeout(300);
    const panel = h.byId("run-panel");
    h.assert(await panel.evaluate((el) => el.scrollHeight > el.clientHeight + 100), "the feed scrolls");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    await panel.evaluate((el) => { el.scrollTop = 0; });
    await page.waitForTimeout(200);
    await h.stubScript(script);
    await h.sendPrompt("Analyze again.");
    await h.expectVisible(h.byId("run-panel"));
    for (let i = 0; i < 40 && (await runStateOf()) !== "waiting"; i++) await page.waitForTimeout(250);
    h.assertEqual(await runStateOf(), "waiting", "the second run waits for you");
    await page.waitForTimeout(300);
    h.assert((await atEnd()) <= 8, `the feed follows the new run to its end: ${await atEnd()} px short`);
    await page.setViewportSize({ width: 1280, height: 720 });
  });

  await h.test("the feed is pinned to its end when the Run tab comes back", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await page.setViewportSize({ width: 1280, height: 420 });
    // The steps arrive while the reader is on the Signals tab.
    await h.stubScript(script.map((step, i) => (i === 2 ? { ...step, delayMs: 2500 } : step)));
    const row = page.locator(`[data-testid="signal-row"][data-cis="${CIS}"]`);
    await h.expectVisible(row);
    await row.getByRole("button", { name: "Analyze" }).first().click();
    await h.expectVisible(h.byId("run-state"));
    await h.byId("main-tab-signals").click();
    await h.expectVisible(h.byId("plan-card"));
    await h.byId("main-tab-run").click();
    await page.waitForTimeout(400);
    h.assert(await h.byId("run-panel").evaluate((el) => el.scrollHeight > el.clientHeight + 100), "the feed scrolls");
    h.assert((await atEnd()) <= 8, `the feed is at its end: ${await atEnd()} px short`);
    await page.setViewportSize({ width: 1280, height: 720 });
  });

  await h.test("the chat cards do not animate under reduced motion", async () => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    try {
      await analyze();
      const names = await h.byId("copilot-message-list").evaluate((list) =>
        [...list.querySelectorAll("[class*='animate-']")].map((el) => getComputedStyle(el).animationName));
      h.assert(names.length > 0, "the chat has animated cards to check");
      h.assert(names.every((n) => n === "none"), `no animation: ${JSON.stringify(names)}`);
    } finally {
      await page.emulateMedia({ reducedMotion: "no-preference" });
    }
  });
};
