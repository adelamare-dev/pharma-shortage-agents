import { expect, test } from "@playwright/test";

// The titles start with "offline." so the offline project plays them.
test("offline.security-headers the page forbids framing and limits image sources", async ({ request }) => {
  const response = await request.get("/");
  const csp = response.headers()["content-security-policy"] ?? "";
  expect(csp).toContain("img-src 'self' data: blob:");
  expect(csp).toContain("frame-ancestors 'none'");
  expect(response.headers()["x-frame-options"]).toBe("DENY");
});

test("offline.security-headers the policy blocks nothing the page needs", async ({ page }) => {
  const violations: string[] = [];
  page.on("console", (message) => {
    if (/Content Security Policy/i.test(message.text())) violations.push(message.text());
  });
  await page.goto("/");
  await page.getByTestId("signals-panel").waitFor({ state: "visible" });
  expect(violations).toEqual([]);
});
