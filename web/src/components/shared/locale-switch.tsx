"use client";

import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useTransition } from "react";
import { setLocale } from "@/i18n/actions";
import { localeNames, locales, type Locale } from "@/i18n/config";
import { cn } from "@/lib/utils";

/** Sets the language cookie, then re-renders the server tree in it. `variant="bar"` is the compact pair used in the shell. */
export function useChangeLocale() {
  const router = useRouter();
  const [pending, start] = useTransition();
  return {
    pending,
    change: (l: Locale) => start(async () => { await setLocale(l); router.refresh(); }),
  };
}

export function LocaleSwitch({ className, tone = "default" }: { className?: string; tone?: "default" | "onDark" }) {
  const t = useTranslations("language");
  const current = useLocale();
  const { change, pending } = useChangeLocale();
  return (
    <div role="radiogroup" aria-label={t("label")} aria-busy={pending} className={cn("inline-flex items-center rounded-lg border p-0.5 font-mono text-xs", tone === "onDark" ? "border-current" : "border-border bg-surface-1", className)}>
      {locales.map((l) => {
        const on = l === current;
        return (
          <button
            key={l}
            type="button"
            role="radio"
            aria-checked={on}
            lang={l}
            title={localeNames[l]}
            onClick={() => !on && change(l)}
            className={cn("h-7 rounded-md px-2 uppercase transition-colors", on ? (tone === "onDark" ? "bg-white text-black" : "bg-brand-soft text-foreground") : tone === "onDark" ? "opacity-70 hover:opacity-100" : "text-muted-foreground hover:text-foreground")}
          >
            {l}
          </button>
        );
      })}
    </div>
  );
}
