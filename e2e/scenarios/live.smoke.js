// One real model call: the app starts on the Signals screen and the agent
// answers a greeting. Costs a few tokens, so run it once to confirm Mistral
// access; it does not check the wording of the answer.
// Needs `sfw pnpm demo` running with a real MISTRAL_API_KEY (`sfw pnpm e2e:live`).
async (_page, h) => {
  await h.test("the signals panel is shown and the live agent answers", async () => {
    await h.resetDemo();
    await h.open("/");
    await h.sendPrompt("Hello");
    await h.expectVisible(h.byId("signals-panel"));
    await h.waitForRunEnd();
    h.assert((await h.chatText()).replace("Hello", "").trim().length > 0, "the chat shows a non-empty assistant reply");
  });
};
