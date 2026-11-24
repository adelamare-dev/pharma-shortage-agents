// Analyze is clicked as soon as the row shows after a cold load, while the
// runtime has not yet answered its /info call (held back here so the window is
// deterministic). The click must still leave the user message and the plan card
// in the chat sidebar, not run on an agent instance the chat does not render.
// Needs the stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const CIS = "65652406";
  const ALTERNATIVE_CIS = "66539322";
  const ALTERNATIVE_NAME = "APREPITANT REDDY PHARMA 125 mg";
  const INFO_DELAY_MS = 4000;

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

  await h.test("Analyze right after a cold load reaches the chat", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.stubScript(script);
    const pattern = "**/api/copilotkit/info*";
    await page.route(pattern, async (route) => {
      await page.waitForTimeout(INFO_DELAY_MS);
      await route.continue().catch(() => {});
    });
    try {
      await page.goto("http://localhost:3000/");
      const row = page.locator(`[data-testid="signal-row"][data-cis="${CIS}"]`);
      await h.expectVisible(row);
      const toggle = h.byId("copilot-chat-toggle");
      await h.expectVisible(toggle);
      if ((await h.byId("copilot-sidebar").boundingBox()).x >= 1280) await toggle.click();
      await row.getByRole("button", { name: "Analyze" }).first().click();
      await h.expectVisible(h.byId("copilot-user-message"), 20000);
      await h.expectVisible(h.byId("plan-card"), 60000);
    } finally {
      await page.unroute(pattern);
    }
    h.assert((await h.chatText()).includes("Analyze the shortage of CIS " + CIS), "the chat shows the user message");
  });

  await h.test("the Run tab of a fresh page says no run happened yet", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.expectVisible(h.byId("signals-panel"));
    h.assertEqual(await h.byId("main-tab-signals").getAttribute("aria-selected"), "true", "the page starts on Signals");
    await h.byId("main-tab-run").click();
    await h.expectVisible(h.byId("run-empty"));
  });
};
