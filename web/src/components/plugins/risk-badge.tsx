import { useTranslations } from "next-intl";
import { Bomb, Eye, Radar, Zap } from "lucide-react";
import { cn } from "@/lib/utils";
import type { RiskLevel } from "@/lib/types";

// What a plugin does to the target, in words a newcomer reads at a glance.
const look: Record<RiskLevel, { icon: typeof Eye; tone: string }> = {
  passive: { icon: Eye, tone: "border-sev-low/40 text-sev-low" },
  safe_active: { icon: Zap, tone: "border-sev-medium/40 text-sev-medium" },
  active: { icon: Radar, tone: "border-sev-high/40 text-sev-high" },
  intrusive: { icon: Bomb, tone: "border-sev-critical/40 text-sev-critical" },
};

export function RiskBadge({ risk }: { risk: RiskLevel }) {
  const t = useTranslations("risk");
  const { icon: Icon, tone } = look[risk];
  return <span className={cn("inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-xs whitespace-nowrap", tone)}><Icon className="size-3" aria-hidden />{t(risk)}</span>;
}
