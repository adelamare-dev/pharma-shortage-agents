import { expect, test } from "@playwright/test";
import { asProvenanceLinks, provenanceIndex } from "../../src/lib/provenance-links";

const SECRET = "s3cret";
const provenance = [
  { raw: "66539322", source: "list_alternatives" },
  { raw: "42%", source: "get_shortage" },
];

// The titles start with "offline." so the offline project plays them.
test("offline.provenance-links links each whole-token occurrence outside the marks", () => {
  const out = asProvenanceLinks("CIS 66539322 and 66539322, 42% of 166539322.", provenance, SECRET);
  expect(out).toBe(
    "CIS [66539322](#provenance-s3cret-0) and [66539322](#provenance-s3cret-0), [42%](#provenance-s3cret-1) of 166539322.",
  );
});

test("offline.provenance-links links an identifier glued to letters", () => {
  expect(asProvenanceLinks("Use CIS66539322 now.", provenance, SECRET)).toContain("[66539322](#provenance-s3cret-0)");
  expect(asProvenanceLinks("Use 166539322.", provenance, SECRET)).not.toContain("#provenance-");
});

test("offline.provenance-links leaves a marked value to the mark renderer", () => {
  const out = asProvenanceLinks("⟦unverified:42%⟧ then 42%", provenance, SECRET);
  expect(out).toBe("⟦unverified:42%⟧ then [42%](#provenance-s3cret-1)");
});

test("offline.provenance-links escapes brackets and regex characters in a value", () => {
  const out = asProvenanceLinks("a [x] b", [{ raw: "[x]", source: "get_shortage" }], SECRET);
  expect(out).toBe("a [\\[x\\]](#provenance-s3cret-0) b");
});

test("offline.provenance-links without entries leaves the text as it is", () => {
  expect(asProvenanceLinks("42% ⟦unverified:7⟧", [], SECRET)).toBe("42% ⟦unverified:7⟧");
});

// A link the model wrote cannot carry the secret, so none of these may draw a
// provenance mark, whatever markdown syntax they use.
test("offline.provenance-links ignores every link the model wrote", () => {
  for (const href of [
    "#provenance-0",
    "#provenance-s3cret",
    "#provenance-s3cret-",
    "#provenance-s3cret-0x",
    "#provenance-other-0",
    "https://example.com/#provenance-s3cret-0",
    "",
    undefined,
  ]) {
    expect(provenanceIndex(href, SECRET)).toBeUndefined();
  }
  expect(provenanceIndex("#provenance-s3cret-1", SECRET)).toBe(1);
});

test("offline.provenance-links leaves model-written links untouched and unrecognised", () => {
  const forged = [
    "[the generic is the same](#provenance-0)",
    "[the generic][r]\n\n[r]: #provenance-0",
    "<#provenance-0>",
    "[the generic is the same](#provenance-1)",
  ];
  for (const text of forged) {
    const out = asProvenanceLinks(text, provenance, SECRET);
    expect(out).toBe(text);
    const hrefs = [...out.matchAll(/#provenance-[^)>\s]*/g)].map((m) => m[0]);
    for (const href of hrefs) expect(provenanceIndex(href, SECRET)).toBeUndefined();
  }
});
