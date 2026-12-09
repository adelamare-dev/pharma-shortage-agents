// The supervisor's note already carries an unverified mark (what the figure
// guard leaves after its second failure). The plan card must draw it as the
// `unverified` badge, not as raw brackets, and approval stays possible.
// Needs the stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const CIS = "65652406";

  await h.test("a marked figure in the note shows the badge in the plan card", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript([
      {
        toolCall: {
          name: "request_approval",
          args: {
            cis: CIS,
            note: `Review CIS ${CIS}, about ⟦unverified:42%⟧ of the stock.`,
            alternative_cis: [],
          },
        },
      },
      { text: "Done." },
    ]);
    await h.sendPrompt(`Plan the substitution for CIS ${CIS}.`);
    const card = h.byId("plan-card");
    await h.expectVisible(card);
    const badge = card.locator('[data-testid="unverified-figure"]');
    await h.expectVisible(badge);
    h.assertEqual(await badge.count(), 1, "one unverified badge in the card");
    h.assert((await badge.innerText()).includes("unverified"), "the badge says unverified");
    h.assert(!(await card.innerText()).includes("⟦"), "no raw mark brackets in the card");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    h.assertEqual(await h.byId("approval-receipt").getAttribute("data-outcome"), "approved", "approval stays possible");
  });

  await h.test("an invented CIP13 glued to text gets the badge", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    // The figure guard sends the note back once: the stub writes it twice, then
    // the guard marks the invented CIP13 in place.
    const approval = {
      toolCall: {
        name: "request_approval",
        args: { cis: CIS, note: `Review CIS ${CIS}, presentation CIP13x3400999999999.`, alternative_cis: [] },
      },
    };
    await h.stubScript([approval, approval, { text: "Done." }]);
    await h.sendPrompt(`Plan the substitution for CIS ${CIS}.`);
    const card = h.byId("plan-card");
    await h.expectVisible(card);
    const badge = card.locator('[data-testid="unverified-figure"]');
    await h.expectVisible(badge);
    h.assertEqual(await badge.count(), 1, "one unverified badge in the card");
    h.assert((await badge.innerText()).includes("3400999999999"), "the badge holds the invented CIP13");
    h.assert(!(await card.innerText()).includes("⟦"), "no raw mark brackets in the card");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
  });
};
