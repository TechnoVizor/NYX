import { test } from "node:test";
import assert from "node:assert/strict";
import { fixes, losses, nextSteps, verdict } from "./scan-outcome.ts";
import type { PluginRun, ScanDetail } from "./types.ts";

const run = (over: Partial<PluginRun> = {}): PluginRun => ({
  id: "r1", scan_id: "s1", plugin_id: "projectdiscovery.nuclei", plugin_version: "1", target: { type: "url", value: "https://a.example" },
  targets: [{ type: "url", value: "https://a.example" }, { type: "url", value: "https://b.example:8443" }], attempt: 1, status: "SUCCEEDED",
  error: null, exit_code: 0, event_count: 3, stderr: null, warnings: [], coverage_incomplete: false,
  created_at: "", started_at: null, finished_at: null, ...over,
});

const scan = (over: Partial<ScanDetail> = {}): ScanDetail => ({
  id: "s1", root_target: { type: "domain", value: "target.example" }, plugin_ids: [], plugin_config: {}, profile_id: null, max_depth: 2, max_targets: 500,
  status: "COMPLETED", error: null, created_at: "", started_at: null, finished_at: null,
  targets_in_scope: 12, targets_out_of_scope: 0, runs: { SUCCEEDED: 4 }, events: 100, container_seconds: 30,
  findings_by_severity: {}, findings_info: 0, coverage_incomplete_runs: 0, ...over,
});

test("verdict in plain terms", () => {
  assert.equal(verdict("COMPLETED"), "completed");
  assert.equal(verdict("PARTIAL"), "partial");
  assert.equal(verdict("FAILED"), "failed");
  assert.equal(verdict("CANCELLED"), "cancelled");
  assert.equal(verdict("RUNNING"), "live");
  assert.equal(verdict("PAUSED"), "live");
});

test("a clean run loses nothing", () => assert.deepEqual(losses([run()]), []));

test("a host that stopped answering is named, with its cause", () => {
  const l = losses([run({ warnings: ["b.example:8443 stopped answering (context deadline exceeded): nuclei skipped the rest of its checks there"] })]);
  assert.deepEqual(l, [{ plugin_id: "projectdiscovery.nuclei", where: ["b.example:8443"], fix: "unresponsive", reason: { key: "unresponsiveCause", values: { cause: "context deadline exceeded" } } }]);
  assert.deepEqual(losses([run({ warnings: ["b.example:443 stopped answering: nuclei skipped the rest of its checks there"] })])[0].reason, { key: "unresponsive", values: {} });
});

test("skipped OAST templates are counted, with why", () => {
  const [a] = losses([run({ warnings: ["41 templates need OAST (interactsh) and were skipped: no OAST server is configured, e.g. x.yaml"] })]);
  assert.equal(a.fix, "oast");
  assert.deepEqual(a.reason, { key: "oastMissing", values: { count: 41 } });
  assert.deepEqual(a.where, ["https://a.example", "https://b.example:8443"]);
  const [b] = losses([run({ warnings: ["3 templates need OAST (interactsh) and were skipped: the OAST server could not be reached, e.g. y.yaml"] })]);
  assert.deepEqual(b.reason, { key: "oastUnreachable", values: { count: 3 } });
  // the adapter's count of template requests that hit an uninitialized interactsh client
  const [c] = losses([run({ warnings: ["7 template requests did not run: interactsh client not initialized"] })]);
  assert.equal(c.fix, "oast");
  assert.deepEqual(c.reason, { key: "oastRequests", values: { count: 7 } });
});

test("an unknown warning is shown as written", () =>
  assert.deepEqual(losses([run({ warnings: ["[ERR] could not load templates"] })])[0], {
    plugin_id: "projectdiscovery.nuclei", where: ["https://a.example", "https://b.example:8443"], fix: "other", reason: { raw: "[ERR] could not load templates" },
  }));

test("runs that did not succeed lose all their checks", () => {
  const l = losses([run({ status: "FAILED", error: "Stopped at the plugin's time limit." }), run({ status: "TIMED_OUT", targets: [], target: { type: "domain", value: "c.example" } })]);
  assert.deepEqual(l.map((x) => [x.fix, x.where, x.reason]), [
    ["run", ["https://a.example", "https://b.example:8443"], { raw: "Stopped at the plugin's time limit." }],
    ["run", ["c.example"], { key: "run", values: { status: "TIMED_OUT" } }],
  ]);
});

test("a cancelled scan does not list its cancelled runs as losses", () => {
  assert.equal(losses([run({ status: "CANCELLED", error: "Cancelled." })], true).length, 0);
  assert.equal(losses([run({ status: "CANCELLED", error: "Cancelled." })]).length, 1);
});

test("advice once per kind, in a fixed order", () => {
  const l = losses([run({ status: "FAILED", warnings: ["[WRN] odd", "h:1 stopped answering: nuclei skipped the rest of its checks there", "h:2 stopped answering: nuclei skipped the rest of its checks there"] })]);
  assert.deepEqual(fixes(l), ["unresponsive", "run", "other"]);
});

test("no next steps while the scan runs", () => assert.deepEqual(nextSteps(scan({ status: "RUNNING" }), true), []));

test("next steps follow the data", () => {
  assert.deepEqual(nextSteps(scan({ findings_by_severity: { high: 2, low: 1, critical: 1 }, findings_info: 7, targets_out_of_scope: 3 }), true), [
    { key: "review", values: { count: 4, urgent: 3 } },
    { key: "scope", values: { count: 3 } },
    { key: "info", values: { count: 7 } },
    { key: "rescan" },
  ]);
  assert.deepEqual(nextSteps(scan(), false), [{ key: "clean" }]);
  // Partial with no findings: never "clean", the gaps come first.
  assert.deepEqual(nextSteps(scan({ status: "PARTIAL" }), true), [{ key: "coverage" }, { key: "rescan" }]);
  assert.deepEqual(nextSteps(scan({ status: "FAILED" }), false), []);
});
