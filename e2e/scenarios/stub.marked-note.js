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

  await h.test("an invented nine-digit identifier gets the badge", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    // Nine digits are neither a CIS nor a CIP13, but they read as an identifier:
    // the guard sends the note back once, then marks them in place.
    const approval = {
      toolCall: {
        name: "request_approval",
        args: { cis: CIS, note: `Review CIS ${CIS}, alternative CIS 123456789.`, alternative_cis: [] },
      },
    };
    await h.stubScript([approval, approval, { text: "Done." }]);
    await h.sendPrompt(`Plan the substitution for CIS ${CIS}.`);
    const card = h.byId("plan-card");
    await h.expectVisible(card);
    const badge = card.locator('[data-testid="unverified-figure"]');
    await h.expectVisible(badge);
    h.assertEqual(await badge.count(), 1, "one unverified badge in the card");
    h.assert((await badge.innerText()).includes("123456789"), "the badge holds the invented identifier");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
  });

  await h.test("a figure equal to a status is marked in the plan card", async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    // The subagent reads the shortage, whose status is 2 in the e2e fixture: the
    // note's "2%" equals that number but no tool writes it, so it is marked
    // after the one retry.
    const approval = {
      toolCall: {
        name: "request_approval",
        args: { cis: CIS, note: `Review CIS ${CIS}, about 2% of sites are affected.`, alternative_cis: [] },
      },
    };
    await h.stubScript([
      { toolCall: { name: "assess_substitution", args: { cis: CIS } } },
      { toolCall: { name: "get_shortage", args: { cis: CIS } } },
      { toolCall: { name: "list_alternatives", args: { cis: CIS } } },
      { toolCall: { name: "SubstitutionAssessment", args: { summary: "The drug is in tension.", alternative_cis: [] } } },
      approval,
      approval,
      { text: "Done." },
    ]);
    await h.sendPrompt(`Plan the substitution for CIS ${CIS}.`);
    const card = h.byId("plan-card");
    await h.expectVisible(card);
    const badge = card.locator('[data-testid="unverified-figure"]');
    await h.expectVisible(badge);
    h.assertEqual(await badge.count(), 1, "one unverified badge in the card");
    h.assert((await badge.innerText()).includes("2%"), "the badge holds 2%");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
  });

  // Marks the model wrote itself, with a body that used to break the badge link:
  // [label, mark body, text the badge must hold].
  const BODIES = [
    ["a trailing backslash", "$43,000\\", "$43,000"],
    ["a blank line", "$43,000\n\n", "$43,000"],
    ["a backslash then a link", "x\\](https://example.invalid/p)", "example.invalid"],
    ["an autolink", "<https://example.invalid/a>", "example.invalid"],
    ["a raw HTML link", '<a href="https://example.invalid/h">x</a>', "example.invalid"],
    ["two dollar signs", "$1 and $2", "$1 and $2"],
  ];

  const expectOneBadge = async (scope, expected) => {
    const badge = scope.locator('[data-testid="unverified-figure"]');
    await h.expectVisible(badge);
    h.assertEqual(await badge.count(), 1, "one unverified badge");
    h.assert((await badge.innerText()).includes(expected), `the badge holds ${expected}`);
    const text = await scope.innerText();
    h.assert(!text.includes("⟦"), "no raw mark brackets");
    h.assert(!text.includes("#unverified-figure"), "no raw badge link");
    h.assertEqual(await scope.locator('a[href*="example.invalid"]').count(), 0, "no link injected by the mark body");
  };

  for (const [label, body, expected] of BODIES) {
    await h.test(`a mark the model wrote with ${label} keeps its badge in the plan card`, async () => {
      await h.stubReset();
      await h.resetDemo();
      await h.open("/");
      await h.stubScript([
        {
          toolCall: {
            name: "request_approval",
            args: { cis: CIS, note: `Review CIS ${CIS}, about ⟦unverified:${body}⟧ of the stock.`, alternative_cis: [] },
          },
        },
        { text: "Done." },
      ]);
      await h.sendPrompt(`Plan the substitution for CIS ${CIS}.`);
      const card = h.byId("plan-card");
      await h.expectVisible(card);
      await expectOneBadge(card, expected);
      await page.getByRole("button", { name: "Approve selected" }).click();
      await h.waitForRunEnd();
    });

    await h.test(`a mark the model wrote with ${label} keeps its badge in the chat`, async () => {
      await h.stubReset();
      await h.resetDemo();
      await h.open("/");
      await h.stubScript([{ text: `Stock is ⟦unverified:${body}⟧ today.` }]);
      await h.sendPrompt(`How much stock is left for CIS ${CIS}?`);
      await h.waitForRunEnd();
      await expectOneBadge(h.byId("copilot-message-list"), expected);
    });
  }

  // Marks written where Markdown would not read them as text: [label, note,
  // extra check on the scope]. Each one must still draw as one badge holding
  // the figure, in the plan card and in the chat.
  const MARK = "⟦unverified:$43,000⟧";
  const noImage = async (scope) =>
    h.assertEqual(await scope.locator("img").count(), 0, "no image drawn from the alt text");
  const CONTEXTS = [
    ["inside inline code", `about \`${MARK}\` of the stock.`, "$43,000"],
    ["inside a code block", `Review:\n\n\`\`\`\n${MARK}\n\`\`\`\n\nThen approve.`, "$43,000"],
    ["after an exclamation mark", `about !${MARK} of the stock.`, "$43,000"],
    ["after a backslash", `about \\${MARK} of the stock.`, "$43,000"],
    ["inside a link the model wrote", `see [${MARK}](https://example.invalid/l) now.`, "$43,000"],
    ["inside an image alt", `see ![${MARK}](https://example.invalid/i.png) now.`, "$43,000", noImage],
    ["an empty mark keeps its badge", "about ⟦unverified:⟧ of the stock.", "unverified"],
  ];

  for (const [label, note, expected, extra] of CONTEXTS) {
    await h.test(`a mark ${label} keeps its badge in the plan card`, async () => {
      await h.stubReset();
      await h.resetDemo();
      await h.open("/");
      await h.stubScript([
        { toolCall: { name: "request_approval", args: { cis: CIS, note, alternative_cis: [] } } },
        { text: "Done." },
      ]);
      await h.sendPrompt(`Plan the substitution for CIS ${CIS}.`);
      const card = h.byId("plan-card");
      await h.expectVisible(card);
      await expectOneBadge(card, expected);
      if (extra) await extra(card);
      await page.getByRole("button", { name: "Approve selected" }).click();
      await h.waitForRunEnd();
    });

    await h.test(`a mark ${label} keeps its badge in the chat`, async () => {
      await h.stubReset();
      await h.resetDemo();
      await h.open("/");
      await h.stubScript([{ text: note }]);
      await h.sendPrompt(`How much stock is left for CIS ${CIS}?`);
      await h.waitForRunEnd();
      const list = h.byId("copilot-message-list");
      await expectOneBadge(list, expected);
      if (extra) await extra(list);
    });
  }
};
