"use client";

import { useTranslations } from "next-intl";
import { findingStatusMeta, toneText } from "@/lib/status-meta";
import type { FindingStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Word for a finding status: messages "status.finding.<status>". */
export function useFindingStatusLabel() {
  const t = useTranslations("status.finding");
  return (s: FindingStatus) => t(s);
}

export function FindingStatusText({ status }: { status: FindingStatus }) {
  const label = useFindingStatusLabel()(status);
  const { tone, icon: Icon } = findingStatusMeta[status];
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs", toneText[tone])}>
      <Icon className="size-3.5 shrink-0" aria-hidden />
      {label}
    </span>
  );
}
