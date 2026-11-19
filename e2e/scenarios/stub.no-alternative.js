// A shortage with no same-substance alternative still reaches the pharmacist as
// an escalation: the plan card carries the Escalation badge and the fixed text
// the code adds, and approving it leaves an approved receipt. The stub plays
// the model, supervisor and subagent alike, so the queue follows the order of
// the calls.
// Needs the stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `no_alternative` case of data/cases.json (scenarios cannot read files).
  const CIS = "60996403";
  const FIXED_TEXT =
    "No same-substance alternative exists in the BDPM. A therapeutic alternative is a clinical decision: escalate to the prescribing team.";

  const script = [
    { toolCall: { name: "assess_substitution", args: { cis: CIS } } },
    { toolCall: { name: "get_shortage", args: { cis: CIS } } },
    { toolCall: { name: "list_alternatives", args: { cis: CIS } } },
    {
      toolCall: {
        name: "SubstitutionAssessment",
        args: { summary: "The drug is in shortage and has no same-substance alternative.", alternative_cis: [] },
      },
    },
    {
      toolCall: {
        name: "request_approval",
        args: { cis: CIS, note: "Please review with the prescribing team.", alternative_cis: [] },
      },
    },
    { text: "Done." },
  ];

  await h.test("the plan card escalates and approval leaves a receipt", async () => {
    const pinned = (await h.signals()).signals.filter((s) => s.demoCase).map((s) => s.cis);
    h.assert(pinned.includes(CIS), "the case is a pinned demo case");
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript(script);
    const row = page.locator(`[data-testid="signal-row"][data-cis="${CIS}"]`);
    await h.expectVisible(row);
    await row.getByRole("button", { name: "Analyze" }).first().click();
    const card = h.byId("plan-card");
    await h.expectVisible(card);
    await h.expectVisible(h.byId("plan-escalation"));
    h.assertEqual((await h.byId("plan-escalation").innerText()).trim(), "Escalation", "the badge text");
    h.assert((await card.innerText()).includes(FIXED_TEXT), "the card shows the fixed escalation text");
    h.assertEqual(await h.notes(), [], "no note before the answer");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    const receipt = h.byId("approval-receipt");
    await h.expectVisible(receipt);
    h.assertEqual(await receipt.getAttribute("data-outcome"), "approved", "receipt outcome");
    const stored = await h.notes();
    h.assertEqual(stored.length, 1, "one note stored");
    h.assertEqual(stored[0].cis, CIS, "the note is filed under the case");
    h.assert(stored[0].note.startsWith(FIXED_TEXT), "the stored note starts with the fixed text");
  });
};
