"use client";

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { FileText, ShieldOff } from "lucide-react";
import { EmptyState } from "@/components/shared/empty-state";
import { PluginTile } from "@/components/shared/plugin-tile";
import { Time } from "@/components/shared/time";
import { useApiText } from "@/lib/api/use-api-text";
import { scanLive, useScan, useScanEvidence } from "@/lib/api/hooks";
import { size } from "@/lib/format";

/** One row per plugin run: the raw output it produced, its hash, and how many findings point at it. */
export function ScanEvidence({ scanId }: { scanId: string }) {
  const t = useTranslations("evidence");
  const text = useApiText();
  const locale = useLocale();
  const { data: scan } = useScan(scanId);
  const { data, error, isLoading } = useScanEvidence(scanId, scanLive(scan?.status));
  if (error) return <p role="alert" className="text-sm text-sev-critical">{text(error.message)}</p>;
  if (isLoading || !data) return <p className="text-sm text-muted-foreground">{t("loadingList")}</p>;
  if (!data.length) {
    return (
      <EmptyState icon={FileText} tone="muted">
        {scanLive(scan?.status) ? t("emptyLive") : t("emptyDone")}
      </EmptyState>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-subtle">
        {t("intro", { count: data.length })}
      </p>
      <ul className="flex flex-col gap-2 md:hidden">
        {data.map((e) => (
          <li key={e.id}>
            <Link href={`/app/evidence/${e.id}`} className="flex flex-col gap-1.5 rounded-lg border border-border p-3 hover:bg-surface-3">
              <PluginTile id={e.plugin_id} withName />
              <span className="truncate font-mono text-xs text-muted-foreground">{e.source_targets.map((t) => t.value).join(", ")}</span>
              <span className="font-mono text-xs text-subtle">{e.sha256.slice(0, 16)}… · {size(e.size, locale)} · {t("findingsCount", { count: e.findings })}</span>
            </Link>
          </li>
        ))}
      </ul>
      <div className="hidden overflow-x-auto rounded-lg border border-border bg-card md:block">
        <table className="w-full text-sm">
          <thead className="border-b border-border bg-surface-2 text-left text-xs text-muted-foreground">
            <tr>{[t("col.plugin"), t("col.targets"), "SHA-256", t("col.size"), t("col.findings"), t("stored")].map((h) => <th key={h} className="px-4 py-2.5 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {data.map((e) => (
              <tr key={e.id} className="border-b border-border last:border-0 hover:bg-surface-3">
                <td className="px-4 py-3"><PluginTile id={e.plugin_id} withName /></td>
                <td className="max-w-72 truncate px-4 py-3 font-mono text-xs" title={e.source_targets.map((t) => t.value).join("\n")}>
                  {e.source_targets[0]?.value}{e.source_targets.length > 1 && <span className="text-subtle"> +{e.source_targets.length - 1}</span>}
                </td>
                <td className="px-4 py-3 font-mono text-xs">
                  <Link href={`/app/evidence/${e.id}`} className="hover:underline">{e.sha256.slice(0, 16)}…</Link>
                  {e.redaction_status === "secrets_masked" && <ShieldOff className="ml-1.5 inline size-3.5 text-sev-medium" aria-label={t("hasSecrets")} />}
                </td>
                <td className="px-4 py-3 font-mono text-xs text-muted-foreground">{size(e.size, locale)}</td>
                <td className="px-4 py-3 font-mono text-xs">{e.findings}</td>
                <td className="px-4 py-3 text-xs text-muted-foreground"><Time iso={e.created_at} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
