import { expect, test } from "@playwright/test";

// The titles start with "offline." so the offline project plays them.
// Scoped to the panel: Next adds its own route announcer with role="alert".
// The agent's CORS allows only the localhost origin, so the same page opened on
// 127.0.0.1 cannot load its signals: that is the failure the hint is for.
test("offline.localhost-hint names the localhost URL when the app is opened on 127.0.0.1", async ({ page }) => {
  await page.goto("http://127.0.0.1:3000/");
  const alert = page.getByTestId("signals-panel").getByRole("alert");
  await expect(alert).toContainText("Signals could not be loaded.");
  await expect(alert).toContainText("Open http://localhost:3000");
  // The hint sits on its own line, not glued to the browser's error message.
  expect(await alert.innerText()).toContain("\nOpen http://localhost:3000");
});

test("offline.localhost-hint stays silent on localhost", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("signals-panel")).toBeVisible();
  await expect(page.getByTestId("signals-count")).toBeVisible();
  await expect(page.getByTestId("signals-panel").getByRole("alert")).toHaveCount(0);
});
