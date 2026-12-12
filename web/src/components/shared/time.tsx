"use client";

import { useLocale } from "next-intl";
import { ago } from "@/lib/format";

/** "3 h ago" in the cell, the exact moment on hover; both in the viewer's language. */
export function Time({ iso }: { iso: string }) {
  const locale = useLocale();
  return <time dateTime={iso} title={new Date(iso).toLocaleString(locale)}>{ago(iso, locale)}</time>;
}
