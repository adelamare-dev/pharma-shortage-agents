import { MARK_RE } from "@/lib/figure-guard";

// The href of the link a mark becomes in the Markdown tree; the renderer draws
// a link to it as the badge.
export const BADGE_HREF = "#unverified-figure";

// A minimal view of an mdast node: the fields this file reads or writes.
export type MdNode = {
  type: string;
  value?: string;
  url?: string;
  alt?: string | null;
  title?: string | null;
  children?: MdNode[];
};

const FIRST = 0xe000;
// The end of the Unicode private use area: the sentinels stop there.
const LAST = 0xf8ff;
const PRIVATE_USE = new RegExp(`[${String.fromCharCode(FIRST)}-${String.fromCharCode(LAST)}]`, "g");

// Each mark is cut out of the text before Markdown reads it, and replaced by one
// private-use character that stands for it: i-th mark, character U+E000 + i. The
// character holds no digit, so it never touches the bounds of an identifier, and
// Markdown reads it as plain text wherever it sits (in code, after `!` or `\`,
// in a link or an image alt). The bodies come back in the tree, see remarkMarks.
// A private-use character the text already holds is dropped so that the model
// cannot write a sentinel itself.
export function protectMarks(markdown: string): { text: string; bodies: string[] } {
  const bodies: string[] = [];
  const text = markdown.replace(PRIVATE_USE, "").replace(MARK_RE, (all, body: string) =>
    FIRST + bodies.length > LAST ? all : String.fromCharCode(FIRST + bodies.push(body) - 1),
  );
  return { text, bodies };
}

const BLOCK_PARENTS = new Set(["root", "blockquote", "listItem", "footnoteDefinition"]);

// A remark plugin (use it as `[remarkMarks, bodies]`) that turns every sentinel
// protectMarks left in the tree into a link to BADGE_HREF holding the mark's
// body, wherever the sentinel ended up. A sentinel never stays inside the field
// of a node that would not draw it as text: the node is cut around it, or
// replaced by the badges, and no badge is ever nested in a link.
export function remarkMarks(bodies: string[]): (tree: MdNode) => void {
  const isSentinel = (char: string) => {
    const index = (char.codePointAt(0) ?? 0) - FIRST;
    return index >= 0 && index < bodies.length;
  };
  const badge = (char: string): MdNode => ({
    type: "link",
    url: BADGE_HREF,
    children: [{ type: "text", value: bodies[(char.codePointAt(0) ?? 0) - FIRST] }],
  });
  const holds = (value: string | null | undefined) => !!value && [...value].some(isSentinel);
  const badgesOf = (...values: (string | null | undefined)[]) =>
    values.flatMap((value) => [...(value ?? "")].filter(isSentinel).map(badge));
  const holdsDeep = (node: MdNode): boolean =>
    holds(node.value) ||
    holds(node.url) ||
    holds(node.alt) ||
    holds(node.title) ||
    (node.children ?? []).some(holdsDeep);

  // The text and badges a value is cut into; a piece of text takes `type`.
  const split = (value: string, type: string): MdNode[] => {
    const out: MdNode[] = [];
    let plain = "";
    for (const char of value) {
      if (!isSentinel(char)) {
        plain += char;
        continue;
      }
      if (plain) out.push({ type, value: plain });
      plain = "";
      out.push(badge(char));
    }
    if (plain) out.push({ type, value: plain });
    return out;
  };

  const processChildren = (parent: MdNode): MdNode[] =>
    (parent.children ?? []).flatMap((child) => {
      const out = rewrite(child);
      if (out === null) return [child];
      // Text and badges are phrasing content: a block parent needs a paragraph.
      return BLOCK_PARENTS.has(parent.type) ? [{ type: "paragraph", children: out }] : out;
    });

  // The nodes that replace `node`, or null when it stays as it is.
  const rewrite = (node: MdNode): MdNode[] | null => {
    if (!holdsDeep(node)) return null;
    if (node.value !== undefined && holds(node.value)) {
      return split(node.value, node.type === "text" || node.type === "inlineCode" ? node.type : "text");
    }
    if (node.type === "link") {
      const children = processChildren(node);
      const own = badgesOf(node.url, node.title);
      // A link holding a sentinel anywhere is dissolved: no badge in a link.
      return [...own, ...children];
    }
    if (node.type === "image" || node.type === "imageReference") {
      return badgesOf(node.alt, node.url, node.title);
    }
    node.children = processChildren(node);
    return null;
  };

  return (tree) => {
    tree.children = processChildren(tree);
  };
}
