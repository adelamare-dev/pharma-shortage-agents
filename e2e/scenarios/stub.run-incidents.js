// A rate-limited model call is retried and drawn in the Run tab; a call that
// stays rate-limited ends the run in red with the error banner. The stub plays
// the model (see stub.same-substance.js). Needs the stub stack
// (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const CIS = "65652406";

  const analyze = async (script) => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript(script);
    const row = page.locator(`[data-testid="signal-row"][data-cis="${CIS}"]`);
    await h.expectVisible(row);
    await row.getByRole("button", { name: "Analyze" }).first().click();
  };

  await h.test("a retried 429 shows as a retry cell and the run ends normally", async () => {
    await analyze([{ status: 429, retryAfter: 1 }, { text: "Done." }]);
    const retry = page.locator('[data-testid="run-cell"][data-lane="supervisor"][data-status="retry"]');
    await h.expectVisible(retry);
    h.assert((await retry.innerText()).includes("retried after 1 s"), "the cell says how long it waited");
    await h.waitForRunEnd();
    h.assertEqual(
      await page.locator('[data-testid="run-cell"][data-status="error"]').count(),
      0,
      "no cell is red",
    );
    h.assertEqual(await h.byId("run-error-banner").count(), 0, "no error banner");
    h.assertEqual(await h.byId("run-state").getAttribute("data-state"), "done", "the run is done");
  });

  await h.test("a model call that stays rate-limited ends the run in red", async () => {
    await analyze([
      { status: 429, retryAfter: 1 },
      { status: 429, retryAfter: 1 },
    ]);
    await h.expectVisible(page.locator('[data-testid="run-cell"][data-status="error"]'));
    await h.expectVisible(h.byId("run-error-banner"));
    h.assert((await h.byId("run-panel").innerText()).includes("Failed"), "the failure is named in the timeline");
    h.assertEqual(await h.byId("run-state").getAttribute("data-state"), "failed", "the run failed");
    h.assertEqual(
      await page.locator('[data-testid="run-cell"][data-status="error"]').filter({ hasText: "Failed" }).count(),
      1,
      "a red step says the run failed",
    );
  });
};
