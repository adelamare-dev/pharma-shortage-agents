// The app starts on an empty Signals screen and the agent answers. The stub
// plays the model, so no credit is spent and no real key is needed.
// Needs the stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (_page, h) => {
  await h.test("the signals panel is shown and the agent answers", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript([{ text: "Ready." }]);
    await h.sendPrompt("Hello");
    await h.expectVisible(h.byId("signals-panel"));
    await h.waitForRunEnd();
    h.assert((await h.chatText()).includes("Ready."), "the chat shows the scripted answer");
  });
};
