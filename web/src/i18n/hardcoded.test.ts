import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";

// Every word the user reads must come from messages/*.json. This reads the JSX of every component and page
// and reports text nodes and text attributes written straight in English. It is a heuristic, not a parser:
// anything it flags wrongly goes in ALLOWED with the reason.

const root = new URL("../", import.meta.url);
const files = readdirSync(root, { recursive: true }).map(String).map((f) => f.replaceAll("\\", "/"))
  .filter((f) => f.endsWith(".tsx") && !f.endsWith(".test.tsx") && !f.startsWith("i18n/"));

/** Text that is not language: names, keys, units, code. */
const ALLOWED = [
  /^NYX$/, /^Ctrl [A-Z]$/, /^sha256:$/, /^SHA-256$/, /^\s*v$/,
  /^[A-Z]{2,}$/, // acronyms such as CVE, CWE
  /^© \d{4} NYX$/, // the legal line carries the brand and a year only
];

const clean = (src: string) =>
  src
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/(^|[^:"'`])\/\/.*$/gm, "$1")
    .replace(/&\w+;/g, " ");

const textNodes = [/(?<![=\-])>([^<>{}=;]+)[<{]/g, /\}([^<>{}=;]+)</g];
const attrs = /\b(?:placeholder|aria-label|title|alt|label|info|heading|description|phase)=(?:"([^"]*)"|\{\s*["`]([^"`]*)["`]\s*\})/g;

function found(src: string): string[] {
  const code = clean(src);
  const out: string[] = [];
  for (const re of textNodes) for (const m of code.matchAll(re)) out.push(m[1]);
  for (const m of code.matchAll(attrs)) out.push(m[1] ?? m[2]);
  return out
    .map((t) => t.replace(/\$\{[^}]*\}/g, "").replace(/\s+/g, " ").trim())
    .filter((t) => /[A-Za-z]{2,}/.test(t) && !/^[:)(\[\]?&|]|[();]|\b(return|export)\b/.test(t) && !ALLOWED.some((re) => re.test(t)));
}

test("no English text is written in a component", () => {
  const bad = files.flatMap((f) => found(readFileSync(new URL(f, root), "utf8")).map((t) => `${f}: ${t}`));
  assert.deepEqual(bad, []);
});
