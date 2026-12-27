import { test } from "node:test";
import assert from "node:assert/strict";
import { apiMessage } from "./messages.ts";

test("known API sentences map to a key and their values", () => {
  assert.deepEqual(apiMessage("Wrong email or password."), { key: "api.wrongLogin" });
  assert.deepEqual(apiMessage("No such scan."), { key: "api.noScan" });
  assert.deepEqual(apiMessage("example.org is not in scope."), { key: "api.notInScope", values: { target: "example.org" } });
  assert.deepEqual(apiMessage("Stopped at 50 targets."), { key: "api.stoppedAtTargets", values: { count: "50" } });
  assert.deepEqual(apiMessage("Nuclei is disabled."), { key: "api.pluginDisabled", values: { name: "Nuclei" } });
  assert.deepEqual(apiMessage("example.org is in scope for passive plugins only. Allow active scanning on its scope entry first."), {
    key: "api.passiveOnly", values: { target: "example.org" },
  });
});

test("a sentence the web does not know stays as the API wrote it", () => assert.equal(apiMessage("Something new from the API."), null));

test("a partial scan's coverage sentence is translated", () =>
  assert.deepEqual(apiMessage("Coverage incomplete: 3 plugin runs reported checks they could not run."), { key: "api.coverageIncomplete", values: { count: "3" } }));
