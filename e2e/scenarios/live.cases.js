// The four pinned demo cases, each played end to end on a real model: Analyze,
// plan card, approval, receipt, run total. Costs a few cents in all, so run it
// when a release is due, not on every change. Each case logs its escalation
// flag, guard cell statuses and run total, to quote them in the recap.
// Needs `sfw pnpm demo` running with a real MISTRAL_API_KEY (`sfw pnpm e2e:live`).
async (page, h) => {
  // Same value as RUN_TIMEOUT_MS in e2e/lib/helpers.js (not exposed on `h`).
  const RUN_TIMEOUT_MS = 120000;
  // The cases of data/cases.json (scenarios cannot read files). `escalation`
  // is whether the code finds no known alternative on the committed snapshot,
  // which is what the plan card badge shows.
  const CASES = [
    { name: "same_substance", cis: "65652406", escalation: false },
    { name: "no_alternative_a", cis: "62308535", escalation: true },
    { name: "no_alternative_b", cis: "69608841", escalation: true },
    { name: "no_alternative_c", cis: "60996403", escalation: true },
  ];

  for (const c of CASES) {
    await h.test(`case ${c.cis} (${c.name}) runs to an approved receipt`, async () => {
      await h.resetDemo();
      await h.open("/");
      const row = page.locator(`[data-testid="signal-row"][data-cis="${c.cis}"]`);
      await h.expectVisible(row);
      await row.getByRole("button", { name: "Analyze" }).first().click();
      await h.expectVisible(h.byId("plan-card"), RUN_TIMEOUT_MS);

      h.assertEqual(await h.byId("run-error-banner").count(), 0, "no run error banner");
      const guards = h.byId("run-cell").and(page.locator('[data-lane="guard"]'));
      const guardCount = await guards.count();
      h.assert(guardCount >= 1, "at least one guard cell in the run");
      const guardStatuses = [];
      for (let i = 0; i < guardCount; i++) guardStatuses.push(await guards.nth(i).getAttribute("data-status"));

      const escalationShown = (await h.byId("plan-escalation").count()) > 0;
      if (c.escalation) await h.expectVisible(h.byId("plan-escalation"), 5000);
      h.assertEqual(escalationShown, c.escalation, "the escalation badge");

      // No assertion: every badge of a real run is read by hand against the tool
      // outputs, so the card's text travels with them.
      const card = h.byId("plan-card");
      const badges = await card.locator('[data-testid="unverified-figure"]').allInnerTexts();
      const cardText = await card.innerText();

      await page.getByRole("button", { name: "Approve selected" }).click();
      await h.waitForRunEnd();

      const receipt = h.byId("approval-receipt");
      await h.expectVisible(receipt);
      h.assertEqual(await receipt.getAttribute("data-outcome"), "approved", "receipt outcome");
      await h.expectVisible(h.byId("run-state"), 10000);
      h.assertEqual(await h.byId("run-state").getAttribute("data-state"), "done", "run state");
      await h.expectVisible(h.byId("run-total"), 10000);
      const total = (await h.byId("run-total").innerText()).trim();
      h.assert(/\$0\.\d{4}/.test(total), "the run total shows a cost: " + total);
      h.assert(!total.includes("<"), "the run total is not a lower bound: " + total);

      const summary = { case: c.cis, escalation: escalationShown, guardStatuses, runTotal: total, badges, cardText };
      // The summary is also returned, so `live-result` carries it when there is no console.
      if (typeof console !== "undefined") console.log("live-case " + JSON.stringify(summary));
      return summary;
    });
  }
};
