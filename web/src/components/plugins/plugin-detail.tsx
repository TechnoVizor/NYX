"use client";

import { useLocale, useTranslations } from "next-intl";
import { PageHeader } from "@/components/shared/page-header";
import { RiskBadge } from "@/components/plugins/risk-badge";
import { RunPanel } from "@/components/plugins/run-panel";
import { useApiText } from "@/lib/api/use-api-text";
import { useStatusName } from "@/components/scans/scan-status";
import { useMe, usePlugin } from "@/lib/api/hooks";

export function PluginDetailView({ id }: { id: string }) {
  const t = useTranslations("plugins");
  const apiText = useApiText();
  const tt = useTranslations("targetType");
  const statusName = useStatusName();
  const locale = useLocale();
  const { data: p, error, isLoading } = usePlugin(id);
  const { data: me } = useMe();
  if (isLoading) return <p className="text-sm text-muted-foreground">{t("loadingOne")}</p>;
  if (error || !p) return <p role="alert" className="text-sm text-sev-critical">{error ? apiText(error.message) : t("none")}</p>;
  const m = p.manifest;
  const facts: [string, string][] = [
    [t("accepts"), m.io.accepts.map((a) => tt(a)).join(", ")],
    [t("produces"), m.io.produces.join(", ")],
    [t("limits"), t("limitsValue", { cpu: m.resources.cpu, memory: m.resources.memory_mb, timeout: m.resources.timeout_seconds, rate: m.limits.default_rate_limit })],
    [t("network"), String(m.permissions.network)],
    [t("image"), `${p.image} ${p.digest ? `(${p.digest.slice(0, 19)}…)` : `— ${t("missing")}`}`],
  ];
  return (
    <>
      <PageHeader title={p.name} info={p.description} actions={<RiskBadge risk={p.risk_level} />} />
      <dl className="mb-8 grid gap-x-8 gap-y-2 text-sm sm:grid-cols-[8rem_1fr]">
        {facts.map(([k, v]) => <div key={k} className="contents"><dt className="text-subtle">{k}</dt><dd className="font-mono text-xs leading-6">{v}</dd></div>)}
      </dl>
      {me && me.role !== "viewer" && p.enabled && p.digest && <RunPanel plugin={p} />}
      {!p.enabled && <p className="text-sm text-muted-foreground">{t("disabled")}</p>}
      {p.runs.length > 0 && (
        <section className="mt-8">
          <h2 className="mb-2 text-sm font-semibold">{t("recentRuns")}</h2>
          <ul className="text-xs text-muted-foreground">
            {p.runs.map((r) => <li key={r.id} className="border-b border-border py-1.5 font-mono">{new Date(r.created_at).toLocaleString(locale)} · {r.target.value} · {statusName(r.status)} · {t("events", { count: r.event_count })}</li>)}
          </ul>
        </section>
      )}
    </>
  );
}
