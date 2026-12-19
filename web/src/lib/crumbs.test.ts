import { test } from "node:test";
import assert from "node:assert/strict";
import { crumbs } from "./crumbs.ts";

// The label function stands in for the translator: a crumb shows the message key it would be translated from.
const ru: Record<string, string> = { "nav.scans": "Сканирования", "scanTabs.findings": "Находки" };

test("section", () => assert.deepEqual(crumbs("/app/scans", {}), [{ label: "nav.scans" }]));
test("record with name", () =>
  assert.deepEqual(crumbs("/app/scans/abc123ef-9/findings", { "abc123ef-9": "testbed.nyx-lab.test" }), [
    { label: "nav.scans", href: "/app/scans" },
    { label: "testbed.nyx-lab.test", href: "/app/scans/abc123ef-9", mono: true },
    { label: "scanTabs.findings" },
  ]));
test("unknown id falls back to short id", () => assert.equal(crumbs("/app/findings/0123456789", {})[1].label, "01234567"));
test("settings", () =>
  assert.deepEqual(crumbs("/app/settings/appearance", {}), [{ label: "nav.settings", href: "/app/settings/appearance" }, { label: "settingsTabs.appearance" }]));
test("home and new scan", () => {
  assert.deepEqual(crumbs("/app/dashboard", {}), [{ label: "nav.home" }]);
  assert.deepEqual(crumbs("/app/scans/new", {}), [{ label: "nav.scans", href: "/app/scans" }, { label: "crumbs.newScan" }]);
});

test("screens outside the menu still have words", () => {
  assert.equal(crumbs("/app/evidence/0123456789", {})[0].label, "crumbs.evidence");
  assert.equal(crumbs("/app/audit", {})[0].label, "crumbs.audit");
  assert.equal(crumbs("/app/scans/abc/report", {})[2].label, "crumbs.report");
});
test("labels go through the translator, record names do not", () =>
  assert.deepEqual(crumbs("/app/scans/abc/findings", { abc: "a.example" }, (k) => ru[k] ?? k).map((c) => c.label), ["Сканирования", "a.example", "Находки"]));

test("evidence has no list page: its crumb never links to a 404", () => {
  const c = crumbs("/app/evidence/0123456789", {});
  assert.equal(c[0].label, "crumbs.evidence");
  assert.equal(c[0].href, undefined);
});
test("evidence of a known scan sits under that scan's evidence tab", () =>
  assert.deepEqual(crumbs("/app/evidence/0123456789", { abc: "a.example" }, undefined, "/app/scans/abc/evidence"), [
    { label: "nav.scans", href: "/app/scans" },
    { label: "a.example", href: "/app/scans/abc", mono: true },
    { label: "scanTabs.evidence", href: "/app/scans/abc/evidence" },
    { label: "01234567", mono: true },
  ]));
