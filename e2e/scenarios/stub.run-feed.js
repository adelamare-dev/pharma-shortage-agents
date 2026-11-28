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
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    h.assertEqual(await runStateOf(), "done", "done after the approval");
    h.assertEqual(
      await cell('[data-lane="supervisor"]').filter({ hasText: "Asks you to approve the plan" }).count(),
      1,
      "the resumed run does not repeat the approval request",
    );
    await h.expectVisible(h.byId("run-total"));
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
    await cell('[data-lane="supervisor"]').first().locator('[data-testid="run-cell-toggle"]').focus();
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
};
