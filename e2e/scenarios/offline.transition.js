// A signal whose status changed between the two fixture snapshots names both statuses in
// its row ("Tension → Shortage"). No model is involved.
// Needs the stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  await h.test("the row of a signal that went from tension to shortage shows the transition", async () => {
    await h.open("/");
    const served = await h.signals();
    const changed = served.signals.filter((s) => s.previousStatus === 2 && s.status === 1);
    h.assertEqual(changed.length, 1, "signals that went from status 2 to status 1 in the fixture");
    const { cis, substance } = changed[0];
    const row = h.byId("signal-row").and(page.locator(`[data-cis="${cis}"]`));
    if ((await row.count()) === 0) {
      const group = h.byId("signal-group").and(page.locator(`[data-substance="${substance.key}"]`));
      const trigger = group.getByRole("button").first();
      if ((await trigger.getAttribute("aria-expanded")) === "false") await trigger.click();
    }
    await h.expectVisible(row);
    h.assert((await row.innerText()).includes("Tension → Shortage"), "the row shows Tension → Shortage");
    return { cis };
  });
};
