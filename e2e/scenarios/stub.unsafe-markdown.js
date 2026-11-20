// Markdown from the model must never become a live link or an event handler,
// in the chat or in the plan card's note, and no dialog may open.
// Needs the stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const CIS = "65652406";
  // No digits, so the figure guard has nothing to retry.
  const UNSAFE =
    "See [the ANSM page](javascript:alert(document.domain)) and <img src=x onerror=alert(document.domain)> now.";

  const assertInert = async (scope, where) => {
    h.assertEqual(await scope.locator('a[href^="javascript:" i]').count(), 0, "no javascript: link in " + where);
    h.assertEqual(await scope.locator("[onerror]").count(), 0, "no onerror attribute in " + where);
  };

  await h.test("unsafe markdown in a chat answer stays inert", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    let opened = null;
    page.on("dialog", async (dialog) => {
      opened = dialog.message();
      await dialog.dismiss();
    });
    await h.stubScript([{ text: UNSAFE }]);
    await h.sendPrompt("Say something unsafe.");
    await h.waitForRunEnd();
    await h.expectVisible(page.getByText("the ANSM page"));
    await assertInert(h.byId("copilot-message-list"), "the chat");
    h.assertEqual(opened, null, "no dialog opened");
  });

  await h.test("unsafe markdown in the plan note stays inert", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    let opened = null;
    page.on("dialog", async (dialog) => {
      opened = dialog.message();
      await dialog.dismiss();
    });
    await h.stubScript([
      { toolCall: { name: "request_approval", args: { cis: CIS, note: UNSAFE, alternative_cis: [] } } },
      { text: "Done." },
    ]);
    await h.sendPrompt(`Plan the substitution for CIS ${CIS}.`);
    const card = h.byId("plan-card");
    await h.expectVisible(card);
    await assertInert(card, "the plan card");
    h.assertEqual(opened, null, "no dialog opened");
  });
};
