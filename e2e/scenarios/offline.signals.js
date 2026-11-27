// The Signals screen lists what the agent serves from the e2e fixture snapshots, with
// the source notice below it. No model is involved.
// Needs the stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (_page, h) => {
  await h.test("every served signal is a row, and the source notice is shown", async () => {
    await h.open("/");
    const served = await h.signals();
    h.assert(served.signals.length >= 1, "the agent serves at least one signal");
    await h.expectVisible(h.byId("signals-panel"));
    await h.expectVisible(h.byId("signal-row"));
    // Multi-row groups start closed: open each one before counting its rows.
    const groups = h.byId("signal-group");
    for (let i = 0; i < (await groups.count()); i++) {
      const trigger = groups.nth(i).getByRole("button").first();
      if ((await trigger.getAttribute("aria-expanded")) === "false") await trigger.click();
    }
    h.assertEqual(await h.byId("signal-row").count(), served.signals.length, "rows on screen");
    const footer = await h.byId("source-footer").innerText();
    h.assert(footer.includes("Licence Ouverte"), "the footer names the licence");
    h.assert(footer.includes("Demo, not for clinical use"), "the footer says it is a demo");
    return { rows: served.signals.length, since: served.since };
  });

  await h.test("rows are grouped by active substance and the header counts the groups", async () => {
    const served = await h.signals();
    const perKey = new Map();
    for (const s of served.signals.filter((x) => !x.demoCase)) {
      perKey.set(s.substance.key, (perKey.get(s.substance.key) ?? 0) + 1);
    }
    const multi = [...perKey.values()].filter((n) => n >= 2).length;
    h.assertEqual(await h.byId("signal-group").count(), multi, "groups on screen");
    const demo = served.signals.filter((s) => s.demoCase).length;
    const windowCount = served.signals.length - demo;
    const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
    const expected = `${plural(windowCount, "signal", "signals")} · ${plural(perKey.size, "substance", "substances")}` + (demo ? ` · ${plural(demo, "demo case", "demo cases")}` : "");
    h.assertEqual((await h.byId("signals-count").innerText()).trim(), expected, "header text");
    return { groups: multi, substances: perKey.size };
  });

  await h.test("the demo cases are pinned first with their badge and can be analyzed", async () => {
    const served = await h.signals();
    const pinned = served.signals.filter((s) => s.demoCase).map((s) => s.cis);
    h.assertEqual(pinned.length, 4, "demo cases served");
    const top = h.byId("signal-row");
    const onScreen = [];
    for (let i = 0; i < 4; i++) {
      const row = top.nth(i);
      h.assertEqual(await row.getAttribute("data-demo-case"), "true", `row ${i} is a demo case`);
      onScreen.push(await row.getAttribute("data-cis"));
      h.assert((await row.getByRole("button", { name: "Analyze" }).count()) >= 1, `row ${i} has an Analyze button`);
      h.assert((await row.innerText()).includes("demo case"), `row ${i} shows the demo case badge`);
    }
    h.assertEqual(JSON.stringify(onScreen), JSON.stringify(pinned), "the first four rows are the demo cases");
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

  await h.test("the Run tab shows the same notice, in view", async () => {
    await h.byId("main-tab-run").click();
    await h.expectVisible(h.byId("run-panel"));
    const footer = h.byId("source-footer");
    h.assertEqual(await footer.count(), 1, "one notice for both tabs");
    await h.expectVisible(footer);
    h.assert((await footer.innerText()).includes("Demo, not for clinical use"), "the notice says it is a demo");
    const footerBox = await footer.boundingBox();
    const chatBox = await h.byId("copilot-sidebar").boundingBox();
    h.assert(footerBox.x + footerBox.width <= chatBox.x + 1, "the notice is not under the chat sidebar");
    h.assert(footerBox.y + footerBox.height <= 720, "the notice is inside the 1280x720 viewport");
    const panelBox = await h.byId("run-panel").boundingBox();
    h.assert(panelBox.y + panelBox.height <= footerBox.y + 1, "the Run panel ends above the notice");
    await h.byId("main-tab-signals").click();
  });
};
