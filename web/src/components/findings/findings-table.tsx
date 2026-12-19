"use client";

import { EmptyState } from "@/components/shared/empty-state";
import { Time } from "@/components/shared/time";
import { Choice } from "@/components/shared/choice";
import { useDeferredValue, useEffect, useState } from "react";
import { SearchX, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { FindingStatusText, useFindingStatusLabel } from "@/components/findings/finding-status";
import { SeverityBadge } from "@/components/findings/severity-badge";
import { PluginTile } from "@/components/shared/plugin-tile";
import { useApiText } from "@/lib/api/use-api-text";
import { useFindings, usePlugins } from "@/lib/api/hooks";
import { findingStatuses, severities, type FindingStatus, type Severity } from "@/lib/types";
import { cn, param, syncQuery, type SearchParams } from "@/lib/utils";


export function LoadMore({ more, busy, onMore }: { more: boolean; busy: boolean; onMore: () => void }) {
  const t = useTranslations("common");
  if (!more) return null;
  return <div><Button variant="outline" onClick={onMore} disabled={busy}>{busy ? t("loading") : t("loadMore")}</Button></div>;
}

const statusChoices = ["active", "all", ...findingStatuses];

export function FindingsTable({ scanId, searchParams }: { scanId?: string; searchParams?: SearchParams }) {
  const t = useTranslations("findings");
  const ts = useTranslations("severity");
  const text = useApiText();
  const statusLabel = useFindingStatusLabel();
  const [sev, setSev] = useState<Severity[]>(() =>
    severities.filter((s) => param(searchParams, "severity").split(",").includes(s)));
  const [status, setStatus] = useState(() =>
    statusChoices.includes(param(searchParams, "status")) ? param(searchParams, "status") : "active");
  const [plugin, setPlugin] = useState(() => param(searchParams, "plugin"));
  const [q, setQ] = useState(() => param(searchParams, "q"));
  const query = useDeferredValue(q.trim());
  const filtered = sev.some((s) => s !== "info") || status !== "active" || !!plugin || !!query;
  useEffect(() => {
    syncQuery({ severity: sev.join(","), status: status === "active" ? "" : status, plugin, q: query });
  }, [sev, status, plugin, query]);
  const clear = () => { setSev((v) => (v.includes("info") ? ["info"] : [])); setStatus("active"); setPlugin(""); setQ(""); };
  const { data: plugins } = usePlugins();
  const statuses: FindingStatus[] = status === "active" ? ["open", "confirmed"] : status === "all" ? [] : [status as FindingStatus];
  const { data, error, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useFindings({
    severity: sev, status: statuses, plugin_id: plugin || undefined, scan_id: scanId, q: query || undefined,
  });
  const rows = data?.pages.flatMap((p) => p.items) ?? [];
  const onePlugin = new Set(rows.map((r) => r.plugin_id)).size <= 1; // a column with one value says nothing
  const toggle = (s: Severity) => setSev(sev.includes(s) ? sev.filter((x) => x !== s) : [...sev.filter((x) => x !== "info"), s]);
  // Info findings (versions, headers) are not risks: the API leaves them out unless asked for by name, so they get a tab.
  const info = sev.includes("info");
  const infoTotal = data?.pages[0].info_total;
  const tabs = [
    { on: !info, label: t("tabs.severity"), pick: () => setSev([]) },
    { on: info, label: infoTotal === undefined ? t("tabs.info") : `${t("tabs.info")} · ${infoTotal}`, pick: () => setSev(["info"]) },
  ];

  return (
    <div className="flex flex-col gap-4">
      <div role="group" aria-label={t("tabs.label")} className="flex gap-1 border-b border-border">
        {tabs.map((tab) => (
          <button key={tab.label} type="button" onClick={tab.pick} aria-pressed={tab.on}
            className={cn("-mb-px border-b-2 px-3 py-2 text-sm", tab.on ? "border-brand font-medium text-foreground" : "border-transparent text-muted-foreground hover:text-foreground")}>
            {tab.label}
          </button>
        ))}
      </div>
      {info && <p className="text-xs text-muted-foreground">{t("tabs.infoHint")}</p>}
      <div className="flex flex-wrap items-center gap-2">
        {!info && severities.filter((s) => s !== "info").map((s) => (
          <button key={s} type="button" onClick={() => toggle(s)} aria-pressed={sev.includes(s)}
            className={cn("rounded-lg border px-2 py-1 text-xs", sev.includes(s) ? "border-brand bg-brand-soft text-foreground" : "border-input text-muted-foreground")}>
            {ts(s)}
          </button>
        ))}
        <Choice value={status} onChange={setStatus} label={t("status")} options={[{ value: "active", label: t("statusActive") }, { value: "all", label: t("statusAll") }, ...findingStatuses.map((s) => ({ value: s, label: statusLabel(s) }))]} />
        <Choice value={plugin} onChange={setPlugin} label={t("plugin")} options={[{ value: "", label: t("pluginAll") }, ...(plugins ?? []).map((p) => ({ value: p.id, label: p.name }))]} />
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")} aria-label={t("searchAria")} className="max-w-xs" />
        {data && <span className="ml-auto text-xs text-subtle">{t("count", { count: data.pages[0].total })}</span>}
      </div>
      {error && <p role="alert" className="text-sm text-sev-critical">{text(error.message)}</p>}
      {isLoading ? <p className="text-sm text-muted-foreground">{t("loading")}</p> : !rows.length ? (
        <EmptyState icon={filtered ? SearchX : ShieldCheck} tone={filtered ? "muted" : "green"}>
          {filtered ? (
            <>{t("noMatch")} <button type="button" onClick={clear} className="text-foreground underline">{t("clearFilters")}</button></>
          ) : scanId ? t("emptyScan") : t("empty")}
        </EmptyState>
      ) : (
        <>
        {/* Phones: one card per finding; the table needs more width than a phone has. */}
        <ul className="flex flex-col gap-2 md:hidden">
          {rows.map((f, i) => (
            <li key={f.id} data-tour={i === 0 ? "finding-row" : undefined}>
              <Link href={`/app/findings/${f.id}`} className="flex flex-col gap-1.5 rounded-lg border border-border p-3 hover:bg-surface-3">
                <span className="flex items-center gap-2"><SeverityBadge severity={f.severity} /><FindingStatusText status={f.status} /></span>
                <span className="font-medium">{f.title}</span>
                <span className="truncate font-mono text-xs text-muted-foreground">{f.matched_at}</span>
              </Link>
            </li>
          ))}
        </ul>
        <div className="hidden overflow-x-auto rounded-lg border border-border bg-card md:block">
          <table className="w-full text-sm">
            <thead className="border-b border-border bg-surface-2 text-left text-xs text-muted-foreground">
              <tr>{[t("col.severity"), t("col.finding"), t("col.where"), ...(onePlugin ? [] : [t("col.plugin")]), t("col.status"), t("col.lastSeen")].map((h) => <th key={h} className="px-4 py-2.5 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((f, i) => (
                <tr key={f.id} data-tour={i === 0 ? "finding-row" : undefined} className="border-b border-border last:border-0 hover:bg-surface-3">
                  <td className="px-4 py-3"><SeverityBadge severity={f.severity} /></td>
                  <td className="px-4 py-3">
                    <Link href={`/app/findings/${f.id}`} className="font-medium hover:underline">{f.title}</Link>
                    {f.unverified_inference && <span className="ml-2 text-xs text-subtle" title={t("unverifiedTitle")}>{t("unverified")}</span>}
                  </td>
                  <td className="max-w-80 truncate px-4 py-3 font-mono text-xs" title={f.matched_at}>{f.matched_at}</td>
                  {!onePlugin && <td className="px-4 py-3"><PluginTile id={f.plugin_id} withName /></td>}
                  <td className="px-4 py-3"><FindingStatusText status={f.status} /></td>
                  <td className="px-4 py-3 text-xs text-muted-foreground"><Time iso={f.last_seen} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </>
      )}
      <LoadMore more={!!hasNextPage} busy={isFetchingNextPage} onMore={() => fetchNextPage()} />
    </div>
  );
}
