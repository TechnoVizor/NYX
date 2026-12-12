"use client";

import { useTranslations } from "next-intl";
import { scanStatusMeta, toneText } from "@/lib/status-meta";
import type { RunStatus, ScanStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Word for a scan or run status: messages "status.scan.<STATUS>". */
export function useStatusName() {
  const t = useTranslations("status.scan");
  return (s: ScanStatus | RunStatus) => t(s);
}

export function StatusText({ status }: { status: ScanStatus | RunStatus }) {
  const label = useStatusName()(status);
  const { tone, icon: Icon, spin } = scanStatusMeta[status];
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs", toneText[tone])}>
      <Icon className={cn("size-3.5 shrink-0", spin && "animate-spin motion-reduce:animate-none")} aria-hidden />
      {label}
    </span>
  );
}
