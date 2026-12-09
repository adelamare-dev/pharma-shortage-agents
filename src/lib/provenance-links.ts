import { MARK_RE } from "@/lib/figure-guard";

export type ProvenanceEntry = { raw: string; source: string };

const hrefOf = (secret: string, index: number) => `#provenance-${secret}-${index}`;

// The entry index a link points to, only when the link carries `secret`: a link
// the model wrote cannot, so it never draws a provenance mark.
export function provenanceIndex(href: string | undefined, secret: string): number | undefined {
  const prefix = `#provenance-${secret}-`;
  if (!href?.startsWith(prefix)) return undefined;
  const digits = href.slice(prefix.length);
  return /^[0-9]+$/.test(digits) ? Number(digits) : undefined;
}

const escapeRegExp = (value: string) => value.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&");
const escapeLinkText = (value: string) => value.replace(/([\[\]])/g, "\\$1");

// Turns each whole-token occurrence of a provenance value in the text outside
// the unverified marks into a markdown link to a fragment carrying the
// entry's index and a per-render secret the model cannot know. The source name never travels in the link: the renderer reads
// it from the entry. The marks are copied as they are, for the renderer to draw.
export function asProvenanceLinks(content: string, provenance: ProvenanceEntry[], secret: string): string {
  const indexOf = new Map<string, number>();
  provenance.forEach((entry, i) => {
    if (entry.raw && !indexOf.has(entry.raw)) indexOf.set(entry.raw, i);
  });
  if (indexOf.size === 0) return content;
  const raws = [...indexOf.keys()].sort((a, b) => b.length - a.length);
  // Only another digit bounds a token, as in the agent ("CIS66539322" holds the
  // CIS 66539322). `\p{N}`, not `\d`: in JS `\d` sees ASCII digits only, while
  // the agent's `\d` sees every script's digits.
  const token = new RegExp(
    String.raw`(?<!\p{N})(?:${raws.map(escapeRegExp).join("|")})(?!\p{N})`,
    "gu",
  );
  const link = (plain: string) =>
    plain.replace(token, (raw) => `[${escapeLinkText(raw)}](${hrefOf(secret, indexOf.get(raw) ?? 0)})`);
  let out = "";
  let last = 0;
  for (const m of content.matchAll(MARK_RE)) {
    out += link(content.slice(last, m.index)) + m[0];
    last = m.index + m[0].length;
  }
  return out + link(content.slice(last));
}
