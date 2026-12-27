import { test } from "node:test";
import assert from "node:assert/strict";
import { barSeries, barTotals, headline, profileFor, ring, statCells } from "./home.ts";
import type { Dashboard } from "./types.ts";

const zero = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };
const day = (i: number, by?: Partial<typeof zero>) => {
  const b = { ...zero, ...by };
  return { date: `2026-10-${String(i).padStart(2, "0")}`, count: Object.values(b).reduce((a, n) => a + n, 0), ...(by ? { by_severity: b } : {}) };
};
const dash = (over: Partial<Dashboard> = {}): Dashboard => ({
  open_by_severity: { critical: 1, high: 11, medium: 3, low: 2 }, open_info: 4,
  open_total: 17, assets_total: 20, assets_new_7d: 19,
  findings_per_day: Array.from({ length: 30 }, (_, i) => day(i + 1, i >= 27 ? { high: 2, low: 1 } : {})),
  recent_scans: [], top_assets: [], ...over,
});

test("headline carries the urgent count; the words come from messages", () => {
  assert.deepEqual(headline(12), { urgent: 12 });
  assert.deepEqual(headline(0), { urgent: 0 });
});

test("stat cells", () => {
  const c = statCells(dash());
  assert.deepEqual(c.map((x) => [x.key, x.value, x.href, x.delta]), [
    ["urgent", 12, "/app/findings?severity=critical,high", undefined],
    ["open", 17, "/app/findings", undefined],
    ["assets", 20, "/app/assets", 19],
    ["new", 9, "/app/findings", undefined],
  ]);
  assert.equal(statCells(dash({ assets_new_7d: 0 }))[2].delta, undefined);
});

test("bars stack bottom-up and drop empty segments", () => {
  const { bars, max } = barSeries([day(1, { critical: 1, low: 2 }), day(2, {})]);
  assert.deepEqual(bars[0].segments, [{ severity: "low", value: 2 }, { severity: "critical", value: 1 }]);
  assert.deepEqual(bars[1].segments, []);
  assert.equal(max, 3);
});
test("all-zero days keep max at 1", () => assert.equal(barSeries([day(1, {}), day(2, {})]).max, 1));
test("an older API without by_severity draws one neutral segment", () =>
  assert.deepEqual(barSeries([{ date: "2026-10-01", count: 4 }]).bars[0].segments, [{ severity: "unknown", value: 4 }]));

test("ring shares", () => {
  const r = ring({ critical: 0, high: 12, medium: 3, low: 1, info: 0 });
  assert.deepEqual(r.map((x) => x.severity), ["high", "medium", "low"]);
  assert.equal(r.reduce((a, x) => a + x.share, 0), 1);
  assert.deepEqual(ring(zero), []);
});

test("no headline until the numbers are in", () => assert.equal(headline(null), null));

test("the bars' legend counts what the bars draw", () =>
  assert.deepEqual(barTotals([day(1, { high: 2, low: 1 }), day(2, { high: 1 }), { date: "2026-10-03", count: 5 }]), { critical: 0, high: 3, medium: 0, low: 1, info: 0 }));

test("a picked profile that is gone falls back to Balanced", () => {
  const usable = [{ id: "b", name: "Balanced", builtin: true }, { id: "q", name: "Quick", builtin: true }];
  assert.equal(profileFor(usable, "q"), "q");
  assert.equal(profileFor(usable, "deep"), "b");
  assert.equal(profileFor([{ id: "c", name: "Custom", builtin: false }], null), "c");
  assert.equal(profileFor([], "deep"), undefined);
});
