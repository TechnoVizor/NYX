import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { copyFor } from "./steps.ts";

const facts = { role: "admin" as const, scopeCount: 1, scans: [{ id: "s1", status: "FAILED" as const, error: "Runner down." }], findingsTotal: 0, reviewedTotal: 0 };
// The key stands in for its words: the test checks which message each step asks for.
const t = (key: string) => key;

test("a failed scan offers Run again, wherever the user is", () => {
  for (const path of ["/app/dashboard", "/app/findings"]) {
    const c = copyFor({ step: "scan", index: 3, variant: "scan-failed" }, facts, path, t);
    assert.equal(c.primary?.label, "tour.runAgain");
    assert.ok(c.body.startsWith("Runner down."));
  }
});

test("a done step says so on its own screen and moves on with Next", () => {
  const cases = [["target", 2, "/app/targets", "target-form"], ["scan", 3, "/app/scans", "nav-scans"], ["review", 5, "/app/findings", "finding-row"]] as const;
  for (const [step, index, path, target] of cases) {
    const c = copyFor({ step, index, variant: "done" }, facts, path, t);
    assert.equal(c.name, { target: "tour.names.targets", scan: "tour.names.scan", review: "tour.names.review" }[step]);
    assert.deepEqual(c.primary, { label: step === "review" ? "tour.finish" : "tour.next", ack: true }, step);
    assert.equal(c.target, target, step);
  }
});

test("every tour card has its words in both languages", () => {
  const msgs = (l: string) => JSON.parse(readFileSync(new URL(`../../messages/${l}.json`, import.meta.url), "utf8"));
  const lookup = (m: unknown, key: string) => key.split(".").reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], m);
  const views = [["welcome", "default"], ["target", "default"], ["target", "done"], ["target", "waiting-admin"], ["scan", "default"], ["scan", "done"], ["scan", "scan-running"], ["scan", "scan-failed"], ["findings", "no-findings"], ["findings", "default"], ["review", "done"], ["review", "default"]] as const;
  for (const l of ["en", "ru"]) {
    const m = msgs(l);
    for (const [step, variant] of views) for (const part of ["title", "body"]) assert.equal(typeof lookup(m, `tour.${step}.${variant}.${part}`), "string", `${l}: tour.${step}.${variant}.${part}`);
  }
});
