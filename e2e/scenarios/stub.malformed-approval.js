// A malformed approval answer is still refused, and the receipt says why. The
// browser's resume request is rewritten on its way to the runtime so its
// `effectIds` is something the card never offered, as a hand-made client could
// send it. Nothing may be stored, and the receipt must not read like the
// pharmacist's own rejection.
// Needs the stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `no_alternative` case of data/cases.json (scenarios cannot read files).
  const CIS = "60996403";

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
        args: { cis: CIS, note: "Please review this shortage.", alternative_cis: [] },
      },
    },
    { text: "Done." },
  ];

  // Replaces every `effectIds` in a parsed body, also inside JSON-encoded strings,
  // and counts the replacements actually made.
  let rewritten = 0;
  const rewrite = (value, effectIds) => {
    if (typeof value === "string") {
      try {
        const inner = JSON.parse(value);
        if (inner && typeof inner === "object") return JSON.stringify(rewrite(inner, effectIds));
      } catch {}
      return value;
    }
    if (Array.isArray(value)) return value.map((v) => rewrite(v, effectIds));
    if (value && typeof value === "object") {
      const out = {};
      for (const [k, v] of Object.entries(value)) {
        if (k === "effectIds") rewritten++;
        out[k] = k === "effectIds" ? effectIds : rewrite(v, effectIds);
      }
      return out;
    }
    return value;
  };

  const cases = [
    { name: "an effect that was not shown", effectIds: ["watchlist"], reason: 'malformed answer: unknown effect: "watchlist"' },
    {
      name: "a repeated effect",
      effectIds: ["prescriber_note", "prescriber_note"],
      reason: 'malformed answer: repeated effect: "prescriber_note"',
    },
    { name: "an id that is not a string", effectIds: [42], reason: "malformed answer: effect id is not a string: 42" },
  ];

  for (const { name, effectIds, reason } of cases) {
    await h.test(`${name} is rejected with its reason`, async () => {
      await h.stubReset();
      await h.resetDemo();
      await h.open("/");
      await h.stubScript(script);
      const row = page.locator(`[data-testid="signal-row"][data-cis="${CIS}"]`);
      await h.expectVisible(row);
      await row.getByRole("button", { name: "Analyze" }).first().click();
      await h.expectVisible(h.byId("plan-card"));
      const before = await h.notes();
      const pattern = "**/api/copilotkit**";
      rewritten = 0;
      await page.route(pattern, async (route) => {
        const body = route.request().postData();
        if (body && body.includes("effectIds")) {
          return route.continue({ postData: JSON.stringify(rewrite(JSON.parse(body), effectIds)) });
        }
        return route.continue();
      });
      try {
        await page.getByRole("button", { name: "Approve selected" }).click();
        await h.waitForRunEnd();
      } finally {
        await page.unroute(pattern);
      }
      h.assert(rewritten > 0, "the resume request was not rewritten: no effectIds was replaced");
      const receipt = h.byId("approval-receipt");
      await h.expectVisible(receipt);
      h.assertEqual(await receipt.getAttribute("data-outcome"), "rejected", "receipt outcome");
      const text = await receipt.innerText();
      h.assert(text.includes(reason), `the receipt says why (${JSON.stringify(text)})`);
      h.assertEqual(await h.notes(), before, "nothing was stored");
    });
  }
};
