"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { skipToken, useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { crumbs } from "@/lib/crumbs";
import type { AssetDetail, EvidenceDetail, FindingDetail, ScanDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

// Names come from queries the page already ran; nothing is fetched just for the breadcrumb.
const useCached = <T,>(queryKey: unknown[]) => useQuery<T>({ queryKey, queryFn: skipToken }).data;

export function Breadcrumbs() {
  const t = useTranslations();
  const pathname = usePathname();
  const [, , section, id] = pathname.split("/");
  const scan = useCached<ScanDetail>(["scans", id]);
  const finding = useCached<FindingDetail>(["findings", "one", id]);
  const asset = useCached<AssetDetail>(["assets", "one", id]);
  // Evidence has no list of its own: it sits under its scan's evidence tab.
  const evidenceScan = useCached<EvidenceDetail>(["evidence", "one", id])?.scan_id;
  const parentScan = useCached<ScanDetail>(["scans", evidenceScan ?? ""]);
  const name = (section === "scans" && scan?.root_target.value) || (section === "findings" && finding?.title) || (section === "assets" && asset?.value) || undefined;
  const names: Record<string, string> = { ...(id && name ? { [id]: name } : {}), ...(evidenceScan && parentScan ? { [evidenceScan]: parentScan.root_target.value } : {}) };
  const parent = section === "evidence" && evidenceScan ? `/app/scans/${evidenceScan}/evidence` : undefined;
  const items = crumbs(pathname, names, t, parent);

  return (
    <nav aria-label={t("nav.breadcrumb")} className="min-w-0">
      <ol className="flex min-w-0 items-center gap-1.5 text-[13px]">
        {items.map((c, i) => (
          <li key={i} className={cn("flex min-w-0 items-center gap-1.5", i < items.length - 1 && "max-md:hidden")}>
            {i > 0 && <ChevronRight className="size-3.5 shrink-0 text-subtle max-md:hidden" aria-hidden />}
            {c.href ? (
              <Link href={c.href} className={cn("truncate text-muted-foreground transition-colors hover:text-foreground", c.mono && "font-mono")}>
                {c.label}
              </Link>
            ) : (
              <span aria-current="page" className={cn("truncate font-medium text-foreground", c.mono && "font-mono")}>
                {c.label}
              </span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
