"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { ArrowRight, CircleCheck, CircleSlash, CircleX, Contrast, type LucideIcon } from "lucide-react";
import { SeverityBadge } from "@/components/findings/severity-badge";
import { useStatusName } from "@/components/scans/scan-status";
import { PluginTile } from "@/components/shared/plugin-tile";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api/client";
import { useFindings, useMe, usePluginName } from "@/lib/api/hooks";
import { useApiText } from "@/lib/api/use-api-text";
import { fixes, losses, nextSteps, verdict, type Loss, type Step, type Verdict } from "@/lib/scan-outcome";
import { toneText, type Tone } from "@/lib/status-meta";
import { severities, type PluginRun, type ScanDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

const look: Record<Exclude<Verdict, "live">, { tone: Tone; icon: LucideIcon; border: string }> = {
  completed: { tone: "green", icon: CircleCheck, border: "border-sev-low/40" },
  partial: { tone: "orange", icon: Contrast, border: "border-sev-high/50" },
  failed: { tone: "red", icon: CircleX, border: "border-sev-critical/50" },
  cancelled: { tone: "muted", icon: CircleSlash, border: "border-border" },
};
const SHOWN = 8;
const panel = "rounded-lg border bg-card p-5";

/** Coverage and what to do next, once a scan has finished. Nothing while it runs. */
export function ScanOutcome({ scan, runs }: { scan: ScanDetail; runs: PluginRun[] | undefined }) {
  const v = verdict(scan.status);
  if (v === "live") return null;
  return (
    <>
      <Coverage scan={scan} v={v} runs={runs} />
      <Summary scan={scan} />
    </>
  );
}

function Coverage({ scan, v, runs }: { scan: ScanDetail; v: Exclude<Verdict, "live">; runs: PluginRun[] | undefined }) {
  const t = useTranslations("outcome");
  const apiText = useApiText();
  const statusName = useStatusName();
  const name = usePluginName();
  const [all, setAll] = useState(false);
  const ls = losses(runs ?? [], v === "cancelled");
  const { tone, icon: Icon, border } = look[v];
  const reason = (l: Loss) =>
    "raw" in l.reason ? apiText(l.reason.raw)
      : t(`reason.${l.reason.key}`, l.reason.key === "run" ? { status: statusName(l.reason.values.status as PluginRun["status"]) } : l.reason.values);
  return (
    <section id="coverage" aria-labelledby="coverage-title" className={cn(panel, border, "flex scroll-mt-20 flex-col gap-4")}>
      <div className="flex items-start gap-3">
        <Icon className={cn("mt-0.5 size-5 shrink-0", toneText[tone])} aria-hidden />
        <div className="flex flex-col gap-1">
          <h2 id="coverage-title" className="text-[15px] font-semibold">{t(`verdict.${v}`)}</h2>
          <p className="text-sm text-muted-foreground">{t(`verdictBody.${v}`)}</p>
          {scan.error && <p className="text-xs text-muted-foreground">{apiText(scan.error)}</p>}
        </div>
      </div>
      {!ls.length && !runs && scan.coverage_incomplete_runs > 0 && <p className="text-sm">{t("lossesPending", { count: scan.coverage_incomplete_runs })}</p>}
      {ls.length > 0 && (
        <>
          <div className="flex items-baseline gap-3">
            <h3 className="text-sm font-semibold">{t("lossesTitle")}</h3>
            <span className="text-xs text-muted-foreground">{t("lossesCount", { count: ls.length })}</span>
          </div>
          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-sm">
              <thead className="border-b border-border bg-surface-2 text-left text-xs text-muted-foreground">
                <tr>{[t("col.where"), t("col.plugin"), t("col.reason")].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
              </thead>
              <tbody>
                {(all ? ls : ls.slice(0, SHOWN)).map((l, i) => (
                  <tr key={i} className="border-b border-border align-top last:border-0">
                    <td className="px-3 py-2 font-mono text-xs break-all">
                      {l.where.slice(0, 3).join(", ")}
                      {l.where.length > 3 && <span className="font-sans text-subtle"> {t("more", { count: l.where.length - 3 })}</span>}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap"><span className="inline-flex items-center gap-2"><PluginTile id={l.plugin_id} />{name(l.plugin_id)}</span></td>
                    <td className="px-3 py-2 text-xs">{reason(l)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!all && ls.slice(SHOWN).length ? <div><Button variant="outline" onClick={() => setAll(true)}>{t("showAll", { count: ls.length })}</Button></div> : null}
          <div>
            <h3 className="mb-2 text-sm font-semibold">{t("fixTitle")}</h3>
            <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm text-muted-foreground">
              {fixes(ls).map((f) => <li key={f}>{t(`fix.${f}`)}</li>)}
            </ul>
          </div>
        </>
      )}
    </section>
  );
}

function Summary({ scan }: { scan: ScanDetail }) {
  const t = useTranslations("outcome");
  const { data: me } = useMe();
  const canScan = me?.role === "admin" || me?.role === "analyst";
  // The API ranks by severity: the first rows are the most severe of this scan.
  const { data } = useFindings({ scan_id: scan.id });
  const top = data?.pages[0].items.slice(0, 3) ?? [];
  const vulns = severities.reduce((n, s) => n + (s === "info" ? 0 : scan.findings_by_severity[s] ?? 0), 0);
  const steps = nextSteps(scan, canScan);
  const stats: [string, number][] = [
    [t("stat.targets"), scan.targets_in_scope], [t("stat.findings"), vulns], [t("stat.info"), scan.findings_info], [t("stat.outOfScope"), scan.targets_out_of_scope],
  ];
  return (
    <section aria-labelledby="summary-title" className={cn(panel, "flex flex-col gap-5 border-border")}>
      <h2 id="summary-title" className="text-[15px] font-semibold">{t("summaryTitle")}</h2>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {stats.map(([k, n]) => (
          <div key={k} className="rounded-lg border border-border p-3">
            <p className="text-xs text-subtle">{k}</p>
            <p className="mt-1 font-mono text-lg">{n}</p>
          </div>
        ))}
      </div>
      {vulns > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          {severities.filter((s) => s !== "info" && scan.findings_by_severity[s]).map((s) => (
            <span key={s} className="flex items-center gap-1.5"><SeverityBadge severity={s} /><span className="font-mono text-xs">{scan.findings_by_severity[s]}</span></span>
          ))}
        </div>
      )}
      {top.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold">{t("top")}</h3>
          <ul className="rounded-lg border border-border text-sm">
            {top.map((f) => (
              <li key={f.id} className="border-b border-border last:border-0">
                <Link href={`/app/findings/${f.id}`} className="flex min-w-0 items-center gap-3 px-3 py-2 hover:bg-surface-3">
                  <SeverityBadge severity={f.severity} />
                  <span className="min-w-0 truncate font-medium">{f.title}</span>
                  <span className="ml-auto min-w-0 truncate font-mono text-xs text-muted-foreground max-sm:hidden">{f.matched_at}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      {steps.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold">{t("nextTitle")}</h3>
          <ol className="flex flex-col gap-2">
            {steps.map((s) => <NextStep key={s.key} step={s} scan={scan} />)}
          </ol>
        </div>
      )}
    </section>
  );
}

const hrefs: { [k in Step["key"]]?: (id: string) => string } = {
  review: (id) => `/app/scans/${id}/findings`,
  coverage: () => "#coverage",
  scope: () => "/app/targets",
  info: (id) => `/app/scans/${id}/findings?severity=info`,
};

function NextStep({ step, scan }: { step: Step; scan: ScanDetail }) {
  const t = useTranslations("outcome");
  const ts = useTranslations("scan");
  const apiText = useApiText();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const href = hrefs[step.key]?.(scan.id);
  // Same target, plugins, settings and depth as this scan.
  const rescan = async () => {
    setErr("");
    setBusy(true);
    try {
      const s = await api.startScan({
        target: scan.root_target, plugin_ids: scan.plugin_ids, max_depth: scan.max_depth, plugin_config: scan.plugin_config, profile_id: scan.profile_id ?? undefined,
      });
      router.push(`/app/scans/${s.id}`);
    } catch (x) {
      setErr(x instanceof ApiError ? apiText(x.message) : ts("generic"));
      setBusy(false);
    }
  };
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-border px-3 py-2.5 text-sm">
      <span className="min-w-0 flex-1 basis-64">{t(`next.${step.key}`, step.values)}</span>
      {step.key === "rescan" ? (
        <Button variant="outline" onClick={rescan} disabled={busy}>{busy ? t("starting") : t("action.rescan")}</Button>
      ) : href && (
        <Link href={href} className="inline-flex shrink-0 items-center gap-1 text-[13px] text-muted-foreground hover:text-foreground">
          {t(`action.${step.key}`)} <ArrowRight className="size-3.5" aria-hidden />
        </Link>
      )}
      {err && <p role="alert" className="w-full text-xs text-sev-critical">{err}</p>}
    </li>
  );
}
