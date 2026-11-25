import { expect, test } from "@playwright/test";
import { asProvenanceLinks } from "../../src/lib/provenance-links";

const markToLink = (mark: string) => `<${mark}>`;
const provenance = [
  { raw: "66539322", source: "list_alternatives" },
  { raw: "42%", source: "get_shortage" },
];

// The titles start with "offline." so the offline project plays them.
test("offline.provenance-links links each whole-token occurrence outside the marks", () => {
  const out = asProvenanceLinks("CIS 66539322 and 66539322, 42% of 166539322.", provenance, markToLink);
  expect(out).toBe(
    "CIS [66539322](#provenance-0) and [66539322](#provenance-0), [42%](#provenance-1) of 166539322.",
  );
});

test("offline.provenance-links leaves a marked value to the mark renderer", () => {
  const out = asProvenanceLinks("⟦unverified:42%⟧ then 42%", provenance, markToLink);
  expect(out).toBe("<⟦unverified:42%⟧> then [42%](#provenance-1)");
});

test("offline.provenance-links escapes brackets and regex characters in a value", () => {
  const out = asProvenanceLinks("a [x] b", [{ raw: "[x]", source: "get_shortage" }], markToLink);
  expect(out).toBe("a [\\[x\\]](#provenance-0) b");
});

test("offline.provenance-links without entries only draws the marks", () => {
  expect(asProvenanceLinks("42% ⟦unverified:7⟧", [], markToLink)).toBe("42% <⟦unverified:7⟧>");
});
