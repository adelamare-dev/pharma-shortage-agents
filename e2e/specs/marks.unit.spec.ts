import { expect, test } from "@playwright/test";
import { BADGE_HREF, protectMarks, remarkMarks, type MdNode } from "../../src/lib/marks";

// The sentinels protectMarks writes: the i-th mark is U+E000 + i.
const S0 = String.fromCharCode(0xe000);
const S1 = String.fromCharCode(0xe001);
const S5 = String.fromCharCode(0xe005);
const text = (value: string): MdNode => ({ type: "text", value });
const badge = (body: string): MdNode => ({ type: "link", url: BADGE_HREF, children: [text(body)] });
const run = (bodies: string[], tree: MdNode): MdNode => {
  remarkMarks(bodies)(tree);
  return tree;
};

// The titles start with "offline." so the offline project plays them.
test("offline.marks protectMarks swaps each mark for one private-use character", () => {
  expect(protectMarks("a ⟦unverified:x⟧ b ⟦unverified:⟧")).toEqual({ text: `a ${S0} b ${S1}`, bodies: ["x", ""] });
  expect(protectMarks("no mark, 42% and CIS 12345678")).toEqual({ text: "no mark, 42% and CIS 12345678", bodies: [] });
});

test("offline.marks protectMarks keeps the whole body, line breaks included", () => {
  expect(protectMarks("⟦unverified:$1\n\n$2\\⟧!")).toEqual({ text: `${S0}!`, bodies: ["$1\n\n$2\\"] });
});

test("offline.marks protectMarks drops a private-use character the text already holds", () => {
  expect(protectMarks(`a${S5}b ⟦unverified:x⟧`)).toEqual({ text: `ab ${S0}`, bodies: ["x"] });
});

test("offline.marks rule 1: text and inlineCode are cut around the sentinel", () => {
  const tree = run(["$43,000"], {
    type: "root",
    children: [
      {
        type: "paragraph",
        children: [text(`about ${S0} of`), { type: "inlineCode", value: `x${S0}y` }],
      },
    ],
  });
  expect(tree.children).toEqual([
    {
      type: "paragraph",
      children: [
        text("about "),
        badge("$43,000"),
        text(" of"),
        { type: "inlineCode", value: "x" },
        badge("$43,000"),
        { type: "inlineCode", value: "y" },
      ],
    },
  ]);
});

test("offline.marks rule 1: a code or html node becomes text, in a paragraph under a block", () => {
  const tree = run(["a", "b"], {
    type: "root",
    children: [
      { type: "code", value: `1${S0}2` },
      { type: "blockquote", children: [{ type: "html", value: `<b>${S1}</b>` }] },
      { type: "paragraph", children: [{ type: "html", value: `<i>${S0}` }] },
    ],
  });
  expect(tree.children).toEqual([
    { type: "paragraph", children: [text("1"), badge("a"), text("2")] },
    {
      type: "blockquote",
      children: [{ type: "paragraph", children: [text("<b>"), badge("b"), text("</b>")] }],
    },
    { type: "paragraph", children: [text("<i>"), badge("a")] },
  ]);
});

test("offline.marks rule 2: a link or image field holding a sentinel is replaced by the badges", () => {
  const tree = run(["u", "t", "alt"], {
    type: "paragraph",
    children: [
      { type: "link", url: `https://x.invalid/${S0}`, title: S1, children: [text("label")] },
      { type: "image", alt: `a${String.fromCharCode(0xe002)}`, url: "https://x.invalid/i.png" },
      { type: "image", alt: "plain", url: `https://x.invalid/${S1}` },
    ],
  });
  expect(tree.children).toEqual([badge("u"), badge("t"), text("label"), badge("alt"), badge("t")]);
});

test("offline.marks rule 3: a link with a sentinel below it is unwrapped, so no badge sits in a link", () => {
  const tree = run(["$43,000"], {
    type: "paragraph",
    children: [
      {
        type: "link",
        url: "https://x.invalid/l",
        children: [text("see "), { type: "emphasis", children: [text(S0)] }],
      },
      { type: "link", url: "https://x.invalid/k", children: [text("kept")] },
    ],
  });
  expect(tree.children).toEqual([
    text("see "),
    { type: "emphasis", children: [badge("$43,000")] },
    { type: "link", url: "https://x.invalid/k", children: [text("kept")] },
  ]);
});

test("offline.marks rule 4: a private-use character with no body stays as it is", () => {
  const tree = run(["only"], {
    type: "paragraph",
    children: [text(`a${S1}b`), { type: "link", url: `https://x.invalid/${S1}`, children: [text("l")] }],
  });
  expect(tree.children).toEqual([
    text(`a${S1}b`),
    { type: "link", url: `https://x.invalid/${S1}`, children: [text("l")] },
  ]);
});
