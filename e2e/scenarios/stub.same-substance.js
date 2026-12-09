// A same-substance shortage is analyzed, the plan is approved, and the approval
// changes the store. The stub plays the model, supervisor and subagent alike,
// so the queue follows the order of the calls: supervisor, the subagent's two
// data tools and its structured answer, supervisor, then the final text.
// Needs the stub stack (`node e2e/fixtures/stack.mjs`, or `pnpm e2e`).
async (page, h) => {
  // The `same_substance` case of data/cases.json (scenarios cannot read files).
  const CIS = "65652406";
  // An available same-substance alternative of that case in the e2e fixture
  // (e2e/fixtures/snapshots; `find_alternatives`, first one in its order).
  const ALTERNATIVE_CIS = "66539322";
  const ALTERNATIVE_NAME = "APREPITANT REDDY PHARMA 125 mg";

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

  const analyze = async () => {
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript(script);
    const row = page.locator(`[data-testid="signal-row"][data-cis="${CIS}"]`);
    await h.expectVisible(row);
    await row.getByRole("button", { name: "Analyze" }).first().click();
    await h.expectVisible(h.byId("plan-card"));
  };

  await h.test("approving the plan stores the note and leaves a receipt", async () => {
    const pinned = (await h.signals()).signals.filter((s) => s.demoCase).map((s) => s.cis);
    h.assert(pinned.includes(CIS), "the case is a pinned demo case");
    await analyze();
    h.assertEqual(await h.notes(), [], "no note before the answer");
    h.assertEqual(await h.byId("subagent-step").count(), 0, "the chat lists no subagent step");
    const effect = h.byId("plan-effect");
    h.assertEqual(await effect.count(), 1, "one effect is offered");
    h.assertEqual(await effect.getAttribute("data-effect-id"), "prescriber_note", "the effect id");
    h.assert(await effect.isChecked(), "the effect is ticked by default");
    await h.expectVisible(h.byId("plan-card").getByText(ALTERNATIVE_CIS).first());
    h.assert((await h.byId("plan-card").innerText()).includes(ALTERNATIVE_CIS), "the card shows the alternative");
    await page.getByRole("button", { name: "Approve selected" }).click();
    await h.waitForRunEnd();
    const receipt = h.byId("approval-receipt");
    await h.expectVisible(receipt);
    h.assertEqual(await receipt.getAttribute("data-outcome"), "approved", "receipt outcome");
    h.assert((await receipt.innerText()).includes("Approved by you · 1 effect"), "receipt text");
    const stored = await h.notes();
    h.assertEqual(stored.length, 1, "one note stored");
    h.assertEqual(stored[0].cis, CIS, "the note is filed under the case");
    h.assert(stored[0].note.includes(ALTERNATIVE_CIS), "the note cites the alternative");
    h.assert((await h.chatText()).includes("Assessing substitution: CIS " + CIS), "the substitution card is shown");
    h.assert((await h.chatText()).includes("Done."), "the chat shows the final answer");
  });

  await h.test("hovering a figure of the plan note shows where it came from", async () => {
    await analyze();
    const mark = h.byId("plan-card").locator(`[data-testid="provenance-mark"][data-source="list_alternatives"]`).first();
    await h.expectVisible(mark);
    h.assert((await mark.innerText()).includes(ALTERNATIVE_CIS), "the mark holds the alternative CIS");
    const tooltip = mark.locator('[data-testid="provenance-tooltip"]');
    const opacity = () => tooltip.evaluate((el) => getComputedStyle(el).opacity);
    h.assertEqual(await opacity(), "0", "the tooltip is hidden at rest");
    await mark.hover();
    await page.waitForFunction(
      (el) => getComputedStyle(el).opacity === "1",
      await tooltip.elementHandle(),
    );
    h.assertEqual(
      (await tooltip.innerText()).trim(),
      "from list_alternatives · BDPM 2026-11-10",
      "the tooltip names the source and the BDPM publication date, not the collection date",
    );
    await page.mouse.move(0, 0);
    await mark.focus();
    await page.waitForFunction(
      (el) => getComputedStyle(el).opacity === "1",
      await tooltip.elementHandle(),
    );
    // Wherever a mark sits on its line, the shown tooltip stays inside the chat
    // scroller (hence the viewport): the mark is pushed to the start, the middle
    // and the end of the line, on hover and on keyboard focus.
    const marks = h.byId("plan-card").locator('[data-testid="provenance-mark"]');
    const total = await marks.count();
    h.assert(total > 0, "the note has provenance marks");
    for (let i = 0; i < total; i++) {
      const each = marks.nth(i);
      const box = each.locator('[data-testid="provenance-tooltip"]');
      for (const place of ["start", "middle", "end"]) {
        for (const how of ["hover", "focus"]) {
          await page.mouse.move(0, 0);
          await each.evaluate((el, where) => {
            const scroller = (() => {
              for (let n = el.parentElement; n; n = n.parentElement) {
                if (getComputedStyle(n).overflowX !== "visible") return n;
              }
              return document.documentElement;
            })();
            const room = scroller.getBoundingClientRect().width;
            el.style.display = "inline-block";
            el.style.marginLeft = where === "start" ? "0px" : where === "middle" ? `${room / 2 - 80}px` : `${room - 90}px`;
          }, place);
          if (how === "hover") await each.hover();
          else {
            await each.evaluate((el) => el.blur());
            await each.focus();
          }
          await page.waitForFunction((el) => getComputedStyle(el).opacity === "1", await box.elementHandle());
          const fit = await each.evaluate((el) => {
            const tip = el.querySelector('[data-testid="provenance-tooltip"]').getBoundingClientRect();
            let scroller = document.documentElement;
            for (let n = el.parentElement; n; n = n.parentElement) {
              if (getComputedStyle(n).overflowX !== "visible") {
                scroller = n;
                break;
              }
            }
            const bounds = scroller.getBoundingClientRect();
            return { left: tip.left, right: tip.right, boundsLeft: bounds.left, boundsRight: bounds.right, width: window.innerWidth };
          });
          h.assert(
            fit.left >= fit.boundsLeft - 0.5 && fit.right <= fit.boundsRight + 0.5 && fit.right <= fit.width,
            `mark ${i} at the ${place} (${how}): tooltip ${Math.round(fit.left)}-${Math.round(fit.right)} outside the chat scroller ${Math.round(fit.boundsLeft)}-${Math.round(fit.boundsRight)} (viewport ${fit.width})`,
          );
        }
      }
    }
    await page.getByRole("button", { name: "Reject plan" }).click();
    await h.waitForRunEnd();
  });

  await h.test("rejecting the plan stores nothing", async () => {
    await analyze();
    await page.getByRole("button", { name: "Reject plan" }).click();
    await h.waitForRunEnd();
    const receipt = h.byId("approval-receipt");
    await h.expectVisible(receipt);
    h.assertEqual(await receipt.getAttribute("data-outcome"), "rejected", "receipt outcome");
    h.assertEqual(await h.notes(), [], "nothing stored");
  });

  await h.test("a percentage of the note has no provenance hover", async () => {
    // The case has status 2 in get_shortage, so a "2%" equals a tool number
    // without coming from it: only identifiers carry a provenance hover.
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript([
      {
        toolCall: {
          name: "request_approval",
          args: {
            cis: CIS,
            note: `Consider ${ALTERNATIVE_NAME} (CIS ${ALTERNATIVE_CIS}), about 2% of sites are affected.`,
            alternative_cis: [ALTERNATIVE_CIS],
          },
        },
      },
      { text: "Done." },
    ]);
    // The user writes the percentage, so the figure guard admits it.
    await h.sendPrompt(`Plan for CIS ${CIS} with CIS ${ALTERNATIVE_CIS}, about 2% of sites.`);
    const card = h.byId("plan-card");
    await h.expectVisible(card);
    h.assert((await card.innerText()).includes("2%"), "the card shows the percentage");
    const marks = card.locator('[data-testid="provenance-mark"]');
    h.assertEqual(await marks.count(), 1, "one provenance mark in the card");
    h.assert((await marks.first().innerText()).includes(ALTERNATIVE_CIS), "the mark holds the alternative CIS");
    await page.getByRole("button", { name: "Reject plan" }).click();
    await h.waitForRunEnd();
  });

  await h.test("a CIS glued to text has its provenance hover", async () => {
    // Only digits bound an identifier, on the agent's side and on the web's:
    // "CIS66539322" is the CIS 66539322 for both.
    await h.stubReset();
    await h.resetDemo();
    await h.open("/");
    await h.stubScript([
      {
        toolCall: {
          name: "request_approval",
          args: {
            cis: CIS,
            note: `Consider ${ALTERNATIVE_NAME} (CIS${ALTERNATIVE_CIS}).`,
            alternative_cis: [ALTERNATIVE_CIS],
          },
        },
      },
      { text: "Done." },
    ]);
    await h.sendPrompt(`Plan for CIS ${CIS} with CIS ${ALTERNATIVE_CIS}.`);
    const card = h.byId("plan-card");
    await h.expectVisible(card);
    const mark = card.locator('[data-testid="provenance-mark"]');
    await h.expectVisible(mark);
    h.assertEqual(await mark.count(), 1, "one provenance mark in the card");
    h.assert((await mark.innerText()).includes(ALTERNATIVE_CIS), "the mark holds the alternative CIS");
    h.assertEqual(await mark.getAttribute("data-source"), "list_alternatives", "the mark names its source");
    await page.getByRole("button", { name: "Reject plan" }).click();
    await h.waitForRunEnd();
  });
};
