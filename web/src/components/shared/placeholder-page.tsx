import { Hammer } from "lucide-react";
import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/shared/page-header";

/** Stand-in for screens that are routed but not built yet; messages "placeholder.<id>" say what each is and what brings it. */
export function PlaceholderPage({ id, route, subject }: { id: string; route: string; subject?: string }) {
  const t = useTranslations("placeholder");
  return (
    <>
      <PageHeader title={t(`${id}.title`, { subject: subject ?? "" })} info={t.has(`${id}.description`) ? t(`${id}.description`) : undefined} />
      <div className="panel flex min-h-72 flex-col items-center justify-center gap-3 border-dashed p-10 text-center">
        <span className="flex size-10 items-center justify-center rounded-lg border border-border-strong bg-surface-2">
          <Hammer className="size-4 text-muted-foreground" />
        </span>
        <p className="text-sm font-medium">{t("notBuilt")}</p>
        <p className="max-w-md text-xs text-muted-foreground">{t(`${id}.phase`)}</p>
        <p className="font-mono text-xs text-subtle">{route}</p>
      </div>
    </>
  );
}
