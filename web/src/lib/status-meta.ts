// How each status looks: an icon and a theme hue; the word comes from messages ("status.scan.<STATUS>", "status.finding.<status>").
// Colour never stands alone: the icon and word go with it.

import { CircleCheck, CircleDashed, CircleDot, CircleSlash, Contrast, CircleX, Clock, Loader2, type LucideIcon, Pause, ShieldOff, Zap } from "lucide-react";
import type { FindingStatus, RunStatus, ScanStatus } from "./types.ts";

export type Tone = "green" | "orange" | "red" | "blue" | "yellow" | "muted";
export type StatusMeta = { tone: Tone; icon: LucideIcon; spin?: boolean };

export const toneText: Record<Tone, string> = {
  green: "text-sev-low", orange: "text-sev-high", red: "text-sev-critical", blue: "text-sev-info", yellow: "text-sev-medium", muted: "text-muted-foreground",
};

export const scanStatusMeta: Record<ScanStatus | RunStatus, StatusMeta> = {
  CREATED: { tone: "muted", icon: Clock },
  PENDING: { tone: "muted", icon: Clock },
  RUNNING: { tone: "blue", icon: Loader2, spin: true },
  PAUSED: { tone: "muted", icon: Pause },
  COMPLETED: { tone: "green", icon: CircleCheck },
  SUCCEEDED: { tone: "green", icon: CircleCheck },
  PARTIAL: { tone: "orange", icon: Contrast },
  FAILED: { tone: "red", icon: CircleX },
  TIMED_OUT: { tone: "red", icon: CircleDashed },
  CANCELLED: { tone: "muted", icon: CircleSlash },
};

export const findingStatusMeta: Record<FindingStatus, StatusMeta> = {
  open: { tone: "blue", icon: CircleDot },
  confirmed: { tone: "yellow", icon: Zap },
  false_positive: { tone: "muted", icon: CircleSlash },
  accepted_risk: { tone: "muted", icon: ShieldOff },
  fixed: { tone: "green", icon: CircleCheck },
};
