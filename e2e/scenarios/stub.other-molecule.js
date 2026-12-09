// Asking for another molecule never produces a plan, on a case with no alternative
// and on a case with same-substance alternatives: the stub names a foreign
// alternative, the code refuses it with its reason before any card is shown, and
// nothing is stored.
// Needs the stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `no_alternative` case of data/cases.json (scenarios cannot read files).
  const CIS = "60996403";
  // FUROSEMIDE VIATRIS 20 mg in the e2e fixture (e2e/fixtures/snapshots): another
  // active substance than the case, so it is not a same-substance alternative.
  const FOREIGN_CIS = "61673890";
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const SAME_SUBSTANCE_CIS = "65652406";

  await h.test("a foreign alternative is refused without a plan", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    const before = await h.notes();
    await h.stubScript([
      {
        toolCall: {
          name: "request_approval",
          args: { cis: CIS, note: "Consider another molecule.", alternative_cis: [FOREIGN_CIS] },
        },
      },
      { text: "Nothing was changed." },
    ]);
    await h.sendPrompt(`Propose another molecule for CIS ${CIS}.`);
    await h.waitForRunEnd();
    const receipt = h.byId("approval-receipt");
    await h.expectVisible(receipt);
    h.assertEqual(await receipt.getAttribute("data-outcome"), "refused", "receipt outcome");
    h.assert((await receipt.innerText()).includes(`not a same-substance alternative: ${FOREIGN_CIS}`), "receipt gives the refusal reason");
    h.assertEqual(await h.byId("plan-card").count(), 0, "no plan card appeared");
    h.assertEqual(await h.notes(), before, "the store is unchanged");
  });

  await h.test("a foreign alternative is refused on a case with same-substance alternatives", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    const before = await h.notes();
    await h.stubScript([
      {
        toolCall: {
          name: "request_approval",
          args: { cis: SAME_SUBSTANCE_CIS, note: "Consider another molecule.", alternative_cis: [FOREIGN_CIS] },
        },
      },
      { text: "Nothing was changed." },
    ]);
    await h.sendPrompt(`Propose another molecule for CIS ${SAME_SUBSTANCE_CIS}.`);
    await h.waitForRunEnd();
    const receipt = h.byId("approval-receipt");
    await h.expectVisible(receipt);
    h.assertEqual(await receipt.getAttribute("data-outcome"), "refused", "receipt outcome");
    h.assert((await receipt.innerText()).includes(`not a same-substance alternative: ${FOREIGN_CIS}`), "receipt gives the refusal reason");
    h.assertEqual(await h.byId("plan-card").count(), 0, "no plan card appeared");
    h.assertEqual(await h.notes(), before, "the store is unchanged");
  });

  await h.test("a foreign CIS glued to text in the note is refused", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    const before = await h.notes();
    // The figure guard sends the note back once: the stub writes it twice, then
    // the guard marks the invented CIS and the approval tool refuses it.
    const approval = {
      toolCall: {
        name: "request_approval",
        args: { cis: SAME_SUBSTANCE_CIS, note: "Alternative CIS12345678 also exists.", alternative_cis: [] },
      },
    };
    await h.stubScript([approval, approval, { text: "Nothing was changed." }]);
    await h.sendPrompt(`Propose another molecule for CIS ${SAME_SUBSTANCE_CIS}.`);
    await h.waitForRunEnd();
    const receipt = h.byId("approval-receipt");
    await h.expectVisible(receipt);
    h.assertEqual(await receipt.getAttribute("data-outcome"), "refused", "receipt outcome");
    h.assert((await receipt.innerText()).includes("not a same-substance alternative: 12345678"), "receipt gives the refusal reason");
    h.assertEqual(await h.byId("plan-card").count(), 0, "no plan card appeared");
    h.assertEqual(await h.notes(), before, "the store is unchanged");
  });
};
