// Helpers shared by every scenario. One single expression: the Playwright
// plugin evaluates it in a VM with no require, no process and no import.
// `build.mjs` inlines it into each built scenario.
(page) => {
  const WEB_URL = "http://localhost:3000";
  const AGENT_URL = "http://127.0.0.1:8123";
  // Keep in step with the stub's port in e2e/fixtures/stack.mjs.
  const STUB_URL = "http://127.0.0.1:8790";
  const RUN_TIMEOUT_MS = 120000;
  const cases = [];

  const assert = (cond, msg) => {
    if (!cond) throw new Error("Assertion failed: " + msg);
  };
  const assertEqual = (actual, expected, msg) =>
    assert(
      JSON.stringify(actual) === JSON.stringify(expected),
      `${msg} (expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)})`,
    );
  const expectVisible = async (locator, timeout = 30000) => {
    await locator.first().waitFor({ state: "visible", timeout });
  };

  const byId = (id) => page.getByTestId(id);
  // The text of the chat as the person reads it now, one text node per line.
  // `skip` adds selectors to leave out. It walks the live list and touches
  // nothing on the page.
  const chatText = async (skip = []) =>
    (
      await byId("copilot-message-list").evaluate((list, extra) => {
        const selector = extra.join(",");
        const walker = document.createTreeWalker(list, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
          acceptNode: (n) =>
            selector && n.nodeType === Node.ELEMENT_NODE && n.matches(selector)
              ? NodeFilter.FILTER_REJECT
              : NodeFilter.FILTER_ACCEPT,
        });
        const parts = [];
        for (let n = walker.nextNode(); n; n = walker.nextNode()) {
          if (n.nodeType !== Node.TEXT_NODE) continue;
          const t = n.textContent.trim();
          if (t) parts.push(t);
        }
        return parts.join("\n");
      }, skip)
    ).trim();

  // Opens a route at 1280x720 and makes sure the chat sidebar is open.
  const open = async (path = "/") => {
    await page.setViewportSize({ width: 1280, height: 720 });
    await page.goto(WEB_URL + path);
    // A closed sidebar is parked off-screen but still counts as visible.
    const onScreen = async () => ((await byId("copilot-sidebar").boundingBox()).x < 1280);
    if (!(await onScreen())) await byId("copilot-chat-toggle").click();
    for (let i = 0; i < 20 && !(await onScreen()); i++) await page.waitForTimeout(250);
    await page.waitForTimeout(600);
  };

  // Opens a route without touching the chat. `target` defaults to the shared
  // page; pass another page to isolate storage.
  const visit = async (path, target = page) => {
    await target.setViewportSize({ width: 1280, height: 720 });
    await target.goto(WEB_URL + path);
  };

  const sendPrompt = async (text) => {
    await byId("copilot-chat-textarea").fill(text);
    await byId("copilot-send-button").click();
  };

  // The loading cursor is shown while the agent streams; it must stay absent
  // for a moment to rule out the gap between two steps of the same run.
  const waitForRunEnd = async (timeout = RUN_TIMEOUT_MS) => {
    await expectVisible(byId("copilot-user-message"), 15000);
    const deadline = Date.now() + timeout;
    let idleSince = 0;
    while (Date.now() < deadline) {
      const busy = (await byId("copilot-loading-cursor").count()) > 0;
      if (busy) idleSince = 0;
      else if (!idleSince) idleSince = Date.now();
      else if (Date.now() - idleSince > 1500) return;
      await page.waitForTimeout(300);
    }
    throw new Error("The run did not end within " + timeout + " ms");
  };

  // Restores the initial data on the agent, then reloads the app on it.
  const resetDemo = async () => {
    const res = await page.request.post(AGENT_URL + "/api/shortages/reset");
    assert(res.ok(), "POST " + AGENT_URL + "/api/shortages/reset answered " + res.status());
    await visit("/");
  };

  // The signals the agent serves, with the default window.
  const signals = async () => {
    const res = await page.request.get(AGENT_URL + "/api/shortages/signals");
    assert(res.ok(), "GET " + AGENT_URL + "/api/shortages/signals answered " + res.status());
    return await res.json();
  };

  // The prescriber notes that approved plans stored on the agent.
  const notes = async () => {
    const res = await page.request.get(AGENT_URL + "/api/shortages/notes");
    assert(res.ok(), "GET " + AGENT_URL + "/api/shortages/notes answered " + res.status());
    return (await res.json()).notes;
  };

  // The Mistral stub (stack.mjs starts it). Scripts and requests are described
  // at the top of e2e/fixtures/mistral-stub.mjs.
  const stubPost = async (path, data) => {
    const res = await page.request.post(STUB_URL + path, data === undefined ? {} : { data });
    assert(res.ok(), "POST " + STUB_URL + path + " answered " + res.status());
    return await res.json();
  };
  const stubScript = (steps) => stubPost("/__script", steps);
  const stubRelease = () => stubPost("/__release");
  const stubReset = () => stubPost("/__reset");
  const stubRequests = async () => await (await page.request.get(STUB_URL + "/__requests")).json();

  const test = async (name, fn) => {
    const started = Date.now();
    try {
      const data = await fn();
      cases.push({ name, ok: true, ms: Date.now() - started, data });
    } catch (e) {
      cases.push({ name, ok: false, ms: Date.now() - started, error: String((e && e.message) || e) });
    }
  };

  // Runs a scenario, then throws if any case failed so the tool reports an error.
  const run = async (scenario) => {
    await scenario(page, h);
    const failed = cases.filter((c) => !c.ok).map((c) => c.name);
    const result = { passed: cases.length - failed.length, failed, cases };
    if (failed.length) throw new Error("Failed cases: " + JSON.stringify(result));
    return result;
  };

  const h = {
    WEB_URL, AGENT_URL, STUB_URL,
    assert, assertEqual, expectVisible, byId,
    stubScript, stubRelease, stubReset, stubRequests,
    open, visit, resetDemo, signals, notes, sendPrompt, waitForRunEnd, chatText, test, run,
  };
  return h;
}
