import { expect, test } from "@playwright/test";
import { httpsUrl } from "../../src/lib/safe-url";

// The titles start with "offline." so the offline project plays them.
test("offline.safe-url keeps an https URL", () => {
  expect(httpsUrl("https://ansm.sante.fr/x")).toBe("https://ansm.sante.fr/x");
});

test("offline.safe-url refuses every other scheme and anything that is not a URL", () => {
  for (const value of [
    "http://ansm.sante.fr",
    "javascript:alert(document.domain)",
    "data:text/html,x",
    "",
    "not a url",
  ]) {
    expect(httpsUrl(value)).toBeNull();
  }
});
