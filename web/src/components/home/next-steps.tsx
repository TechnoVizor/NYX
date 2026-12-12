"use client";

import { useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { Check } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { action, type Facts, type ItemId } from "@/lib/tour/progress";
import { cn } from "@/lib/utils";

const focusQuickScan = () => {
  document.getElementById("quick-scan")?.scrollIntoView({ behavior: "smooth", block: "center" });
  document.getElementById("quick-scan-target")?.focus({ preventScroll: true });
};

/** What the current step asks for: one action the role can take, or a sentence when there is nothing to click yet. */
function Action({ id, facts }: { id: ItemId; facts: Facts }) {
  const t = useTranslations("home.steps");
  const primary = buttonVariants({ size: "sm" });
  switch (action(id, facts)) {
    case "add-target":
      return <Link href="/app/targets" className={primary}>{t("addTarget")}</Link>;
    case "wait-admin":
      return <p className="text-sm text-muted-foreground">{t("waitAdmin")}</p>;
    case "start-scan":
      return <button type="button" onClick={focusQuickScan} className={primary}>{t("startScan")}</button>;
    case "watch-scan":
      return (
        <p className="text-sm text-muted-foreground">
          {t("running")} <Link href={`/app/scans/${facts.scans[0].id}`} className="text-foreground underline">{t("watch")}</Link>
        </p>
      );
    case "run-again":
      return (
        <span className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
          {t("failed")}
          <button type="button" onClick={focusQuickScan} className={primary}>{t("runAgain")}</button>
        </span>
      );
    default:
      return <Link href="/app/findings" className={primary}>{t("openFindings")}</Link>;
  }
}

type Props = { facts: Facts; items: { id: ItemId; done: boolean }[]; current: ItemId | null; allDone: boolean; compact?: boolean };

/** After the first scan the path shrinks to one row, so the command center keeps the first viewport. */
function StepsRow({ facts, items, current }: Props) {
  const t = useTranslations("home.steps");
  return (
    <section data-tour="home-steps" aria-label={t("title")} className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-border bg-card px-4 py-3">
      <ol className="flex items-center gap-1.5" aria-hidden>
        {items.map(({ id, done }) => (
          <li key={id} className={cn("h-1.5 w-6 rounded-full", done ? "bg-sev-low" : id === current ? "bg-brand" : "bg-surface-3")} />
        ))}
      </ol>
      <span className="text-sm">
        <span className="text-muted-foreground">{t("next")} </span>
        {current && t(`label.${current}`)}
      </span>
      {current && facts.role !== "viewer" && <div className="ml-auto"><Action id={current} facts={facts} /></div>}
    </section>
  );
}

export function NextSteps(props: Props) {
  const t = useTranslations("home.steps");
  const { facts, items, current, allDone, compact } = props;
  const [open, setOpen] = useState(false);
  const canAct = facts.role !== "viewer";
  if (compact) return allDone ? null : <StepsRow {...props} />;

  if (allDone && !open)
    return (
      <p className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
        <Check className="size-4 shrink-0 text-sev-low" aria-hidden /><span className="flex-1">{t("allDone")}</span>
        <button type="button" onClick={() => setOpen(true)} className="text-foreground underline">{t("show")}</button>
      </p>
    );

  return (
    <section data-tour="home-steps" aria-labelledby="next-steps" className="rounded-lg border border-border bg-surface-1 p-5">
      <h2 id="next-steps" className="text-base font-semibold">{t("title")}</h2>
      <p className="mt-1 text-sm text-muted-foreground">{t("subtitle")}</p>
      <ol className="mt-4 flex flex-col gap-1">
        {items.map(({ id, done }, i) => {
          const now = id === current;
          return (
            <li key={id} className={cn("flex flex-col gap-2 rounded-md px-3 py-2.5", now && "bg-surface-2")}>
              <span className="flex items-center gap-3 text-sm">
                <span
                  className={cn(
                    "flex size-6 shrink-0 items-center justify-center rounded-full border font-mono text-xs",
                    done ? "border-sev-low text-sev-low" : now ? "border-brand text-brand" : "border-input text-subtle",
                  )}
                  aria-hidden
                >
                  {done ? <Check className="size-3.5" /> : i + 1}
                </span>
                <span className={cn(done ? "text-muted-foreground" : now ? "font-medium text-foreground" : "text-muted-foreground")}>
                  {t(`label.${id}`)}
                </span>
                <span className="sr-only">{done ? t("srDone") : now ? t("srCurrent") : t("srTodo")}</span>
              </span>
              {now && canAct && <div className="pl-9"><Action id={id} facts={facts} /></div>}
            </li>
          );
        })}
      </ol>
      {!canAct && <p className="mt-3 text-xs text-muted-foreground">{t("viewer")}</p>}
      {allDone && <button type="button" onClick={() => setOpen(false)} className="mt-3 text-sm text-muted-foreground underline">{t("hide")}</button>}
    </section>
  );
}
