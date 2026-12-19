// What a finished scan covered, what it lost and what to do next: pure, so it is tested without a browser.
// Words come from messages ("outcome.*"); plugin text the app does not know is shown as written.

import type { PluginRun, ScanDetail, Severity } from "./types.ts";

export type Verdict = "live" | "completed" | "partial" | "failed" | "cancelled";
export const verdict = (s: ScanDetail["status"]): Verdict =>
  s === "COMPLETED" ? "completed" : s === "PARTIAL" ? "partial" : s === "FAILED" ? "failed" : s === "CANCELLED" ? "cancelled" : "live";

/** "fix" names the advice under "outcome.fix.<fix>"; a reason with a key is "outcome.reason.<key>", else raw text. */
export type Loss = {
  plugin_id: string; where: string[]; fix: "unresponsive" | "oast" | "run" | "other";
  reason: { key: string; values: Record<string, string | number> } | { raw: string };
};

// The nuclei adapter's words (plugins/projectdiscovery.nuclei/adapter.py); any other warning is shown as written.
const UNRESPONSIVE = /^(\S+) stopped answering(?: \((.+)\))?: nuclei skipped the rest of its checks there$/;
const OAST = /^(\d+) templates need OAST \(interactsh\) and were skipped: (the OAST server could not be reached|no OAST server is configured)/;
const OAST_REQUESTS = /^(\d+) template requests did not run: interactsh client not initialized$/;

/** Every check a scan did not run: runs that did not succeed, and what succeeded runs said they skipped. */
export function losses(runs: PluginRun[], scanCancelled = false): Loss[] {
  const out: Loss[] = [];
  for (const r of runs) {
    const where = r.targets.length ? r.targets.map((t) => t.value) : [r.target.value];
    if (r.status === "FAILED" || r.status === "TIMED_OUT" || (r.status === "CANCELLED" && !scanCancelled)) {
      out.push({ plugin_id: r.plugin_id, where, fix: "run", reason: r.error ? { raw: r.error } : { key: "run", values: { status: r.status } } });
    }
    for (const w of r.warnings ?? []) {
      let m: RegExpMatchArray | null;
      if ((m = w.match(UNRESPONSIVE))) {
        out.push({ plugin_id: r.plugin_id, where: [m[1]], fix: "unresponsive", reason: m[2] ? { key: "unresponsiveCause", values: { cause: m[2] } } : { key: "unresponsive", values: {} } });
      } else if ((m = w.match(OAST))) {
        out.push({ plugin_id: r.plugin_id, where, fix: "oast", reason: { key: m[2].startsWith("no") ? "oastMissing" : "oastUnreachable", values: { count: Number(m[1]) } } });
      } else if ((m = w.match(OAST_REQUESTS))) {
        out.push({ plugin_id: r.plugin_id, where, fix: "oast", reason: { key: "oastRequests", values: { count: Number(m[1]) } } });
      } else {
        out.push({ plugin_id: r.plugin_id, where, fix: "other", reason: { raw: w } });
      }
    }
  }
  return out;
}

/** The advice to show once per kind of loss, in a fixed order. */
export const fixes = (ls: Loss[]): Loss["fix"][] => (["unresponsive", "oast", "run", "other"] as const).filter((f) => ls.some((l) => l.fix === f));

const VULN: Severity[] = ["critical", "high", "medium", "low"];

/** Next steps after a finished scan, most useful first; each is "outcome.next.<key>". Only what the data supports. */
export type Step = { key: "review" | "clean" | "coverage" | "scope" | "info" | "rescan"; values?: Record<string, number> };

export function nextSteps(scan: ScanDetail, canScan: boolean): Step[] {
  const v = verdict(scan.status);
  if (v === "live") return [];
  const vulns = VULN.reduce((n, s) => n + (scan.findings_by_severity[s] ?? 0), 0);
  const urgent = (scan.findings_by_severity.critical ?? 0) + (scan.findings_by_severity.high ?? 0);
  const out: Step[] = [];
  if (vulns) out.push({ key: "review", values: { count: vulns, urgent } });
  else if (v === "completed") out.push({ key: "clean" });
  if (v === "partial") out.push({ key: "coverage" });
  if (scan.targets_out_of_scope) out.push({ key: "scope", values: { count: scan.targets_out_of_scope } });
  if (scan.findings_info) out.push({ key: "info", values: { count: scan.findings_info } });
  if (canScan) out.push({ key: "rescan" });
  return out;
}
