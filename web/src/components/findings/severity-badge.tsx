import { useTranslations } from "next-intl";
import { cn } from "@/lib/utils";
import type { Severity } from "@/lib/types";

const tone: Record<Severity, string> = {
  critical: "border-sev-critical/40 text-sev-critical",
  high: "border-sev-high/40 text-sev-high",
  medium: "border-sev-medium/40 text-sev-medium",
  low: "border-sev-low/40 text-sev-low",
  info: "border-sev-info/40 text-sev-info",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  const t = useTranslations("severity");
  return <span className={cn("inline-flex items-center gap-1.5 rounded border px-1.5 py-0.5 text-xs whitespace-nowrap", tone[severity])}><span className="size-1.5 rounded-full bg-current" aria-hidden />{t(severity)}</span>;
}
