import { test } from "node:test";
import assert from "node:assert/strict";
import { ago, duration, monthDay, size } from "./format.ts";

const now = new Date("2026-10-29T12:00:00Z");

test("recent times read as minutes, hours or days ago, in the viewer's language", () => {
  assert.equal(ago("2026-10-29T11:59:40Z", "en", now), "now");
  assert.equal(ago("2026-10-29T11:15:00Z", "en", now), "45 min. ago");
  assert.equal(ago("2026-10-29T09:00:00Z", "en", now), "3 hr. ago");
  assert.equal(ago("2026-10-27T12:00:00Z", "en", now), "2 days ago");
  assert.equal(ago("2026-10-29T11:59:40Z", "ru", now), "сейчас");
  assert.equal(ago("2026-10-29T11:15:00Z", "ru", now), "45 мин. назад");
  assert.equal(ago("2026-10-29T09:00:00Z", "ru", now), "3 ч назад");
});

test("older times read as a short date", () => {
  assert.equal(ago("2026-10-11T14:32:06Z", "en", now), "Oct 11");
  assert.equal(ago("2025-03-02T10:00:00Z", "en", now), "Mar 2, 2025");
  assert.equal(ago("2026-10-11T14:32:06Z", "ru", now), "11 окт.");
  assert.equal(ago("2025-03-02T10:00:00Z", "ru", now), "2 мар. 2025 г.");
});

test("durations read as seconds, minutes or hours", () => {
  assert.equal(duration(45, "en"), "45 sec");
  assert.equal(duration(1018, "en"), "17 min");
  assert.equal(duration(3900, "en"), "1 hr 5 min");
  assert.equal(duration(3900, "ru"), "1 ч 5 мин");
  assert.equal(duration(45, "ru"), "45 с");
});

test("sizes read in the largest whole unit, with the language's decimal mark", () => {
  assert.equal(size(0, "en"), "0B");
  assert.equal(size(2048, "en"), "2.0 kB");
  assert.equal(size(5 * 1024 * 1024 + 1, "en"), "5.0 MB");
  assert.equal(size(812, "ru"), "812 Б");
  assert.equal(size(2048, "ru"), "2,0 кБ");
});

test("chart dates follow the language", () => {
  assert.equal(monthDay("2026-10-29", "en"), "Oct 29");
  assert.equal(monthDay("2026-10-29", "ru"), "29 окт.");
});
