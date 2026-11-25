// The supervisor calls request_approval with an empty alternative_cis although
// the case has a same-substance alternative: the code fills the alternatives in
// from the store and writes the sentence naming them in the note, so the plan
// card shows them and the stored note keeps their CIS. The stub plays the
// supervisor only, so the queue holds a single tool call and the final text.
// Needs the stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const CIS = "65652406";
  const ALTERNATIVE_CIS = "66539322";

  await h.test("an empty alternative list is filled in by the code", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript([
      {
        toolCall: {
          name: "request_approval",
          args: { cis: CIS, note: "Please review the substitution options.", alternative_cis: [] },
        },
      },
      { text: "Done." },
    ]);
    await h.sendPrompt(`Plan the substitution for CIS ${CIS}.`);
    const card = h.byId("plan-card");
    await h.expectVisible(card);
    // The note renders after the card shell: wait for its last fragment.
    await h.expectVisible(card.locator('[data-testid="provenance-mark"]', { hasText: ALTERNATIVE_CIS }).first());
    const text = await card.innerText();
    h.assert(text.includes("Same-substance alternatives in the BDPM: APREPITANT REDDY PHARMA 125 mg") && text.includes(`(CIS ${ALTERNATIVE_CIS}`) && text.includes(", available)"), "the card shows the code-written sentence");
    h.assertEqual(await h.byId("plan-escalation").count(), 0, "the plan is not an escalation");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    const receipt = h.byId("approval-receipt");
    await h.expectVisible(receipt);
    h.assertEqual(await receipt.getAttribute("data-outcome"), "approved", "receipt outcome");
    const stored = await h.notes();
    h.assertEqual(stored.length, 1, "one note stored");
    h.assert(stored[0].alternativeCis.includes(ALTERNATIVE_CIS), "the stored note holds the alternative CIS");
  });
};
