"use client";

import type { RunStatus } from "@/lib/types";
import { useTranslations } from "next-intl";
import { useStatusName } from "@/components/scans/scan-status";
import { number } from "@/lib/format";
import { useLocale } from "next-intl";
import { useScan } from "@/lib/api/hooks";

export function ScanMetrics({ id }: { id: string }) {
  const t = useTranslations("scan.metrics");
  const statusName = useStatusName();
  const locale = useLocale();
  const { data: s } = useScan(id);
  if (!s) return <p className="text-sm text-muted-foreground">{t("loading")}</p>;
  const runs = Object.values(s.runs).reduce((a, b) => a + (b ?? 0), 0);
  const rows: [string, string | number][] = [
    [t("runs"), runs],
    ...Object.entries(s.runs).map(([k, v]) => [`  ${statusName(k as RunStatus)}`, v ?? 0] as [string, number]),
    [t("containerSeconds"), new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(s.container_seconds)],
    [t("followed"), s.targets_in_scope],
    [t("refused"), s.targets_out_of_scope],
    [t("events"), s.events],
  ];
  return (
    <table className="text-sm">
      <tbody>
        {rows.map(([k, v]) => (
          <tr key={k} className="border-b border-border last:border-0">
            <td className="whitespace-pre py-2 pr-8 text-muted-foreground">{k}</td>
            <td className="py-2 font-mono">{typeof v === "number" ? number(v, locale) : v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
