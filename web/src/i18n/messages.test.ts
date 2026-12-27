import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { defaultLocale, locales } from "./config.ts";

type Tree = { [k: string]: string | Tree };
const load = (l: string): Tree => JSON.parse(readFileSync(new URL(`../messages/${l}.json`, import.meta.url), "utf8"));
const flat = (t: Tree, p = ""): Record<string, string> =>
  Object.fromEntries(Object.entries(t).flatMap(([k, v]) => (typeof v === "string" ? [[p + k, v]] : Object.entries(flat(v, `${p}${k}.`)))));

const en = flat(load("en"));
// Words that stay as they are in every language: product names, protocol and file terms.
const SAME = new Set(["you@company.com", "NYX", "SHA-256", "Ctrl K", "Ctrl B", "CVE", "CWE", "IP", "URL", "CPU", "MB"]);

test("every configured language has a messages file", () => {
  for (const l of locales) assert.ok(existsSync(new URL(`../messages/${l}.json`, import.meta.url)), `messages/${l}.json is missing`);
});

for (const l of locales.filter((x) => x !== defaultLocale)) {
  const other = flat(load(l));

  test(`${l}: has every key of ${defaultLocale}, and no extra ones`, () => {
    const missing = Object.keys(en).filter((k) => !(k in other));
    const extra = Object.keys(other).filter((k) => !(k in en));
    assert.deepEqual({ missing, extra }, { missing: [], extra: [] });
  });

  test(`${l}: placeholders match ${defaultLocale}`, () => {
    const names = (s: string) => [...s.matchAll(/\{(\w+)[,}]/g)].map((m) => m[1]).sort().join();
    const bad = Object.keys(en).filter((k) => k in other && names(en[k]) !== names(other[k]));
    assert.deepEqual(bad, []);
  });

  test(`${l}: nothing is empty or left in English`, () => {
    const same = Object.keys(en).filter((k) => other[k] === en[k] && /[a-z]{3}/i.test(en[k]) && !SAME.has(en[k]));
    assert.deepEqual(same, [], "same text as en: translate it or add it to SAME");
    assert.deepEqual(Object.keys(other).filter((k) => !other[k].trim()), []);
  });
}

test("ru: plurals carry the one / few / many / other forms Russian needs", () => {
  const ru = flat(load("ru"));
  const bad = Object.entries(ru).filter(([, v]) => /\{\w+, plural,/.test(v) && !(/one \{/.test(v) && /few \{/.test(v) && /many \{/.test(v) && /other \{/.test(v)));
  assert.deepEqual(bad.map(([k]) => k), []);
});

test("ru: the glossary terms are used the same way everywhere", () => {
  const ru = flat(load("ru"));
  // Banned synonyms: one concept, one word (see docs/i18n/glossary.md).
  const banned: [RegExp, string][] = [
    [/уязвимост/i, "finding is «находка», not «уязвимость»"],
    [/сканирован.*профил|скан-профил/i, "scan profile is «профиль сканирования»"],
    [/\bскоуп/i, "scope is «область сканирования»"],
    [/свидетельств/i, "evidence is «доказательства»"],
    [/ассет/i, "asset is «актив»"],
  ];
  const hits = Object.entries(ru).flatMap(([k, v]) => banned.filter(([re]) => re.test(v)).map(([, why]) => `${k}: ${why}`));
  assert.deepEqual(hits, []);
});

// A key written in a component that no dictionary holds would show as a raw key in the app. Reads every
// `t("key")` of a translator made by useTranslations/getTranslations; keys built at run time (`${..}`) are covered by the enum tests.
test("every message key a component asks for exists", async () => {
  const { readdirSync } = await import("node:fs");
  const root = new URL("../", import.meta.url);
  const sources = readdirSync(root, { recursive: true }).map(String).map((f) => f.replaceAll("\\", "/")).filter((f) => /\.tsx?$/.test(f) && !/\.test\./.test(f));
  const missing: string[] = [];
  for (const f of sources) {
    const src = readFileSync(new URL(f, root), "utf8");
    const spaces = new Map<string, Set<string>>();
    for (const m of src.matchAll(/const (\w+) = (?:await )?(?:useTranslations|getTranslations)\((?:"([\w.]*)")?\)/g)) (spaces.get(m[1]) ?? spaces.set(m[1], new Set()).get(m[1])!).add(m[2] ?? "");
    for (const [v, nss] of spaces) {
      for (const m of src.matchAll(new RegExp(`\\b${v}(?:\\.rich|\\.has)?\\(\\s*"([\\w.-]+)"`, "g"))) {
        if (![...nss].some((ns) => (ns ? `${ns}.${m[1]}` : m[1]) in en)) missing.push(`${f}: ${v}("${m[1]}") in ${[...nss].join("|") || "root"}`);
      }
    }
  }
  assert.deepEqual(missing, []);
});

test("the enums the app can receive all have words", () => {
  const keys = (prefix: string) => Object.keys(en).filter((k) => k.startsWith(`${prefix}.`)).map((k) => k.slice(prefix.length + 1));
  const has = (prefix: string, values: string[]) => assert.deepEqual(values.filter((v) => !keys(prefix).includes(v)), [], prefix);
  has("severity", ["critical", "high", "medium", "low", "info"]);
  has("status.scan", ["CREATED", "PENDING", "RUNNING", "PAUSED", "COMPLETED", "SUCCEEDED", "PARTIAL", "FAILED", "TIMED_OUT", "CANCELLED"]);
  has("status.finding", ["open", "confirmed", "false_positive", "accepted_risk", "fixed"]);
  has("risk", ["passive", "safe_active", "active", "intrusive"]);
  const targetTypes = JSON.parse(readFileSync(new URL("../../../plugins/schemas/event.schema.json", import.meta.url), "utf8")).properties.target.properties.type.enum as string[];
  has("targetType", targetTypes);
  has("assets.kind", ["http_service", "subdomain", "domain", "ip", "port", "certificate", "endpoint"]);
  has("role", ["admin", "analyst", "viewer"]);
  has("scanTabs", ["overview", "findings", "evidence", "metrics"]);
  has("nav", ["home", "targets", "scans", "findings", "assets", "profiles", "plugins", "settings"]);
  has("appearance.mode", ["light", "dark", "system"]);
  has("home.stat", ["urgent", "open", "assets", "new"]);
  has("home.steps.label", ["account", "target", "scan", "review"]);
  has("outcome.verdict", ["completed", "partial", "failed", "cancelled"]);
  has("outcome.reason", ["unresponsive", "unresponsiveCause", "oastMissing", "oastUnreachable", "run"]);
  has("outcome.fix", ["unresponsive", "oast", "run", "other"]);
  has("outcome.next", ["review", "clean", "coverage", "scope", "info", "rescan"]);
  has("outcome.action", ["review", "coverage", "scope", "info", "rescan"]);
});
