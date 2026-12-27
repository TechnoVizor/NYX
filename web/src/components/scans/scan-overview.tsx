"use client";

import { useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useQueryClient } from "@tanstack/react-query";
import { SeverityBadge } from "@/components/findings/severity-badge";
import { Button } from "@/components/ui/button";
import { EventList } from "@/components/plugins/run-panel";
import { ScanOutcome } from "@/components/scans/scan-outcome";
import { StatusText } from "@/components/scans/scan-status";
import { useApiText } from "@/lib/api/use-api-text";
import { api, ApiError } from "@/lib/api/client";
import { PluginTile } from "@/components/shared/plugin-tile";
import { scanLive, useMe, usePluginName, useRunEvents, useScan, useScanRuns, useScanTargets } from "@/lib/api/hooks";
import { severities } from "@/lib/types";
import { cn } from "@/lib/utils";

export function ScanOverview({ id }: { id: string }) {
  const t = useTranslations("scan");
  const apiText = useApiText();
  const tt = useTranslations("targetType");
  const qc = useQueryClient();
  const { data: scan, error } = useScan(id);
  const live = scanLive(scan?.status);
  const { data: runs } = useScanRuns(id, live);
  const { data: targets } = useScanTargets(id, live);
  const { data: me } = useMe();
  const name = usePluginName();
  const [open, setOpen] = useState<string | null>(null);
  const [err, setErr] = useState("");
  if (error) return <p role="alert" className="text-sm text-sev-critical">{apiText(error.message)}</p>;
  if (!scan) return <p className="text-sm text-muted-foreground">{t("loading")}</p>;
  const canControl = live && (me?.role === "admin" || me?.role === "analyst");

  const act = async (fn: (id: string) => Promise<unknown>) => {
    setErr("");
    try { await fn(id); } catch (x) { setErr(x instanceof ApiError ? apiText(x.message) : t("generic")); }
    qc.invalidateQueries({ queryKey: ["scans", id] });
  };

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-wrap items-center gap-4">
        <span className="flex flex-wrap gap-3">{scan.plugin_ids.map((p) => <PluginTile key={p} id={p} withName />)}</span>
        {live && scan.error && <span className="text-xs text-sev-critical">{apiText(scan.error)}</span>}
        {canControl && (
          <span className="ml-auto flex gap-2">
            {scan.status === "PAUSED"
              ? <Button variant="outline" onClick={() => act(api.resumeScan)}>{t("resume")}</Button>
              : <Button variant="outline" onClick={() => act(api.pauseScan)}>{t("pause")}</Button>}
            <Button variant="outline" onClick={() => act(api.cancelScan)}>{t("cancel")}</Button>
          </span>
        )}
      </section>
      {err && <p role="alert" className="text-sm text-sev-critical">{err}</p>}
      <ScanOutcome scan={scan} runs={runs} />
      {live && (
      <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[[t("followed"), scan.targets_in_scope], [t("outOfScope"), scan.targets_out_of_scope],
          [t("runs"), Object.values(scan.runs).reduce((a, b) => a + (b ?? 0), 0)], [t("eventsTitle"), scan.events]].map(([k, v]) => (
          <div key={k} className="rounded-lg border border-border bg-card p-4">
            <p className="text-xs text-subtle">{k}</p>
            <p className="mt-1 font-mono text-lg">{v}</p>
          </div>
        ))}
      </section>
      )}
      {live && (
      <section className="flex flex-wrap items-center gap-3">
        <span className="text-xs text-subtle">{t("findings")}</span>
        {severities.filter((s) => scan.findings_by_severity[s]).map((s) => (
          <span key={s} className="flex items-center gap-1.5"><SeverityBadge severity={s} /><span className="font-mono text-xs">{scan.findings_by_severity[s]}</span></span>
        ))}
        {!Object.keys(scan.findings_by_severity).length && <span className="text-xs text-muted-foreground">{t("noneYet")}</span>}
        <Link href={`/app/scans/${id}/findings`} className="text-xs underline">{t("openList")}</Link>
      </section>
      )}
      <section>
        <h2 className="mb-3 text-sm font-semibold">{t("runsTitle")}</h2>
        <ul className="rounded-lg border border-border bg-card text-sm">
          {(runs ?? []).map((r) => (
            <li key={r.id} className="border-b border-border last:border-0">
              <button type="button" onClick={() => setOpen(open === r.id ? null : r.id)} aria-expanded={open === r.id} className="flex w-full flex-wrap items-center gap-3 px-4 py-2.5 text-left hover:bg-surface-3">
                <span className="inline-flex items-center gap-2 font-medium"><PluginTile id={r.plugin_id} />{name(r.plugin_id)}</span>
                <StatusText status={r.status} />
                <span className="text-xs text-subtle">{r.targets.length === 1 ? r.targets[0].value : t("targetsCount", { count: r.targets.length })} · {t("events", { count: r.event_count })}{r.attempt > 1 && ` · ${t("attempt", { n: r.attempt })}`}</span>
                {r.coverage_incomplete && <span className="text-xs text-sev-high">{t("skippedChecks", { count: r.warnings.length })}</span>}
                {r.error && <span className="text-xs text-sev-critical">{apiText(r.error).slice(0, 120)}</span>}
              </button>
              {open === r.id && <RunEvents id={r.id} polling={r.status === "PENDING" || r.status === "RUNNING"} />}
            </li>
          ))}
          {!runs?.length && <li className="px-4 py-2.5 text-xs text-subtle">{t("noRuns")}</li>}
        </ul>
      </section>
      <section>
        <h2 className="mb-3 text-sm font-semibold">{t("targetsTitle")}</h2>
        <ul className="rounded-lg border border-border bg-card font-mono text-xs">
          {(targets ?? []).map((tg) => (
            <li key={`${tg.type}:${tg.value}`} className={cn("flex gap-3 border-b border-border px-4 py-1.5 last:border-0", !tg.in_scope && "text-subtle")}>
              <span className="w-28 shrink-0 font-sans">{tt(tg.type)}</span>
              <span className="break-all">{tg.value}</span>
              <span className="ml-auto shrink-0 font-sans">{tg.in_scope ? t("depth", { n: tg.depth }) : tg.refusal && apiText(tg.refusal)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function RunEvents({ id, polling }: { id: string; polling: boolean }) {
  const { data } = useRunEvents(id, polling);
  return <div className="px-4 pb-3"><EventList events={data ?? []} /></div>;
}
