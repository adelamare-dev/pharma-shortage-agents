// The Signals screen lists what the agent serves from the real snapshot, with
// the source notice below it. No model is involved.
// Needs the stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (_page, h) => {
  await h.test("every served signal is a row, and the source notice is shown", async () => {
    await h.open("/");
    const served = await h.signals();
    h.assert(served.signals.length >= 1, "the agent serves at least one signal");
    await h.expectVisible(h.byId("signals-panel"));
    await h.expectVisible(h.byId("signal-row"));
    h.assertEqual(await h.byId("signal-row").count(), served.signals.length, "rows on screen");
    const footer = await h.byId("source-footer").innerText();
    h.assert(footer.includes("Licence Ouverte"), "the footer names the licence");
    h.assert(footer.includes("Demo, not for clinical use"), "the footer says it is a demo");
    return { rows: served.signals.length, since: served.since };
  });

  // The four products of data/cases.json (this scenario cannot read files).
  const DEMO_CASE_CIS = ["65652406", "62308535", "69608841", "60996403"];

  await h.test("the demo cases are always listed with their badge and can be analyzed", async () => {
    for (const cis of DEMO_CASE_CIS) {
      const rows = _page.locator(`[data-testid="signal-row"][data-cis="${cis}"][data-demo-case="true"]`);
      await h.expectVisible(rows);
      const analyze = rows.getByRole("button", { name: "Analyze" });
      h.assert((await analyze.count()) >= 1, `CIS ${cis} has an Analyze button`);
      h.assert((await rows.first().innerText()).includes("demo case"), `CIS ${cis} shows the demo case badge`);
    }
  });

  await h.test("a row keeps its identifiers and the notice stays in view", async () => {
    const first = h.byId("signal-row").first();
    h.assert(/^\d+$/.test(await first.getAttribute("data-cis")), "the row carries its CIS");
    h.assert(["HIGH", "MEDIUM", "LOW"].includes(await first.getAttribute("data-priority")), "the row carries its priority");
    await h.expectVisible(h.byId("source-footer"));
    const footerBox = await h.byId("source-footer").boundingBox();
    const chatBox = await h.byId("copilot-sidebar").boundingBox();
    h.assert(footerBox.x + footerBox.width <= chatBox.x + 1, "the notice is not under the chat sidebar");
    h.assert(footerBox.y + footerBox.height <= 720, "the notice is inside the 1280x720 viewport");
  });
};
