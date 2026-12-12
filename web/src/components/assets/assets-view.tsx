"use client";

import { EmptyState } from "@/components/shared/empty-state";
import { Time } from "@/components/shared/time";
import { Choice } from "@/components/shared/choice";
import { useDeferredValue, useEffect, useState } from "react";
import { Boxes, Globe, Link2, Lock, Network, Plug, SearchX, Server, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { FindingStatusText } from "@/components/findings/finding-status";
import { LoadMore } from "@/components/findings/findings-table";
import { SeverityBadge } from "@/components/findings/severity-badge";
import { StatusText } from "@/components/scans/scan-status";
import { useApiText } from "@/lib/api/use-api-text";
import { useAsset, useAssets } from "@/lib/api/hooks";
import type { Asset } from "@/lib/types";
import { cn, param, syncQuery, type SearchParams } from "@/lib/utils";

// Asset kinds the API reports; their words are messages "assets.kind.<kind>". An unknown kind shows as the API wrote it.
const kinds = ["http_service", "subdomain", "domain", "ip", "port", "certificate", "endpoint"];
const kindIcon: Record<string, typeof Globe> = { http_service: Globe, subdomain: Network, domain: Network, ip: Server, port: Plug, certificate: Lock, endpoint: Link2 };

// A kind keeps one theme hue everywhere, so the list reads by colour before by word.
const kindTone: Record<string, string> = {
  domain: "text-sev-info", subdomain: "text-sev-info", ip: "text-purple", port: "text-sev-high", http_service: "text-sev-low", endpoint: "text-sev-low", certificate: "text-sev-medium",
};

function KindIcon({ kind }: { kind: string }) {
  const kindLabel = useKindLabel();
  const Icon = kindIcon[kind] ?? Boxes;
  return <Icon className={cn("size-4 shrink-0", kindTone[kind] ?? "text-muted-foreground")} aria-label={kindLabel(kind)} />;
}

function HttpCode({ code }: { code: unknown }) {
  if (typeof code !== "number") return null;
  const tone = code < 300 ? "text-sev-low border-sev-low/40" : code < 400 ? "text-sev-info border-sev-info/40" : "text-sev-high border-sev-high/40";
  return <span className={`rounded border px-1 font-mono text-xs ${tone}`}>{code}</span>;
}
const list = "rounded-lg border border-border bg-card text-sm";
const item = "flex items-center gap-3 border-b border-border px-3 py-2 last:border-0";

function useKindLabel() {
  const t = useTranslations("assets");
  return (k: string) => (kinds.includes(k) ? t(`kind.${k}`) : k);
}

/** The attributes worth a glance in the table; the panel shows everything. */
function summary({ data: d }: Asset, expires_: (date: string) => string) {
  const tech = Array.isArray(d.tech) ? d.tech.slice(0, 3).join(", ") : "";
  const expires = typeof d.not_after === "string" ? expires_(d.not_after.slice(0, 10)) : "";
  return [d.title, tech, d.ip, d.subject_cn, d.issuer, expires]
    .filter((v) => v != null && v !== "").map(String).join(" · ");
}

export function AssetsView({ searchParams }: { searchParams?: SearchParams }) {
  const t = useTranslations("assets");
  const locale = useLocale();
  const text = useApiText();
  const kindLabel = useKindLabel();
  const [kind, setKind] = useState(() => (kinds.includes(param(searchParams, "kind")) ? param(searchParams, "kind") : ""));
  const [q, setQ] = useState(() => param(searchParams, "q"));
  const [open, setOpen] = useState<string | null>(null);
  const query = useDeferredValue(q.trim());
  useEffect(() => syncQuery({ kind, q: query }), [kind, query]);
  const { data, error, isLoading, hasNextPage, fetchNextPage, isFetchingNextPage } = useAssets({ kind: kind || undefined, q: query || undefined });
  const rows = data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Choice value={kind} onChange={setKind} label={t("kind.label")} options={[{ value: "", label: t("kind.all") }, ...kinds.map((value) => ({ value, label: kindLabel(value) }))]} />
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")} aria-label={t("searchAria")} className="max-w-xs" />
        {data && <span className="ml-auto text-xs text-subtle">{t("count", { count: data.pages[0].total })}</span>}
      </div>
      {error && <p role="alert" className="text-sm text-sev-critical">{text(error.message)}</p>}
      {isLoading ? <p className="text-sm text-muted-foreground">{t("loading")}</p> : !rows.length ? (
        <EmptyState icon={kind || query ? SearchX : Boxes} tone={kind || query ? "muted" : "brand"}>
          {kind || query ? (
            <>{t("noMatch")} <button type="button" onClick={() => { setKind(""); setQ(""); }} className="text-foreground underline">{t("clearFilters")}</button></>
          ) : (
            t("empty")
          )}
        </EmptyState>
      ) : (
        <>
        {/* Phones: one row per asset with what matters. */}
        <ul className="flex flex-col gap-2 md:hidden">
          {rows.map((a) => (
            <li key={a.id}>
              <button type="button" onClick={() => setOpen(a.id)} className="flex w-full items-center gap-3 rounded-lg border border-border bg-card p-3 text-left hover:bg-surface-3">
                <KindIcon kind={a.kind} />
                <span className="min-w-0 flex-1 truncate font-mono text-xs">{a.value}</span>
                <HttpCode code={a.data.status_code} />
                {a.open_findings > 0 && <span className="flex items-center gap-1 text-xs text-sev-high"><ShieldAlert className="size-3.5" aria-hidden />{a.open_findings}</span>}
              </button>
            </li>
          ))}
        </ul>
        <div className="hidden overflow-x-auto rounded-lg border border-border bg-card md:block">
          <table className="w-full text-sm">
            <thead className="border-b border-border bg-surface-2 text-left text-xs text-muted-foreground">
              <tr>{[t("col.asset"), t("col.details"), t("col.openFindings"), t("col.firstSeen"), t("col.lastSeen")].map((h) => <th key={h} className="px-4 py-2.5 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.id} className="border-b border-border last:border-0 hover:bg-surface-3">
                  <td className="max-w-96 px-4 py-3">
                    <button type="button" onClick={() => setOpen(a.id)} className="flex max-w-full items-center gap-2 font-mono text-xs hover:underline" title={`${kindLabel(a.kind)}: ${a.value}`}>
                      <KindIcon kind={a.kind} /><span className="truncate">{a.value}</span>
                    </button>
                  </td>
                  <td className="max-w-72 px-4 py-3 text-xs text-muted-foreground"><span className="flex items-center gap-2"><HttpCode code={a.data.status_code} /><span className="truncate">{summary(a, (date) => t("expires", { date: new Date(date).toLocaleDateString(locale, { timeZone: "UTC" }) }))}</span></span></td>
                  <td className="px-4 py-3 font-mono text-xs">{a.open_findings || "—"}</td>
                  <td className="px-4 py-3 text-xs text-muted-foreground"><Time iso={a.first_seen} /></td>
                  <td className="px-4 py-3 text-xs text-muted-foreground"><Time iso={a.last_seen} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </>
      )}
      <LoadMore more={!!hasNextPage} busy={isFetchingNextPage} onMore={() => fetchNextPage()} />
      <Dialog open={!!open} onOpenChange={(o) => !o && setOpen(null)}>
        <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-2xl">{open && <AssetPanel id={open} />}</DialogContent>
      </Dialog>
    </div>
  );
}

function AssetPanel({ id }: { id: string }) {
  const t = useTranslations("assets");
  const text = useApiText();
  const kindLabel = useKindLabel();
  const { data: a, error } = useAsset(id);
  if (error) return <p role="alert" className="text-sm text-sev-critical">{text(error.message)}</p>;
  if (!a) return <p className="text-sm text-muted-foreground">{t("loadingOne")}</p>;
  return (
    <div className="flex flex-col gap-5">
      <DialogHeader><DialogTitle className="break-all font-mono text-sm">{a.value}</DialogTitle></DialogHeader>
      <p className="text-xs text-subtle">{kindLabel(a.kind)} · {t("firstSeen")} <Time iso={a.first_seen} /> · {t("lastSeen")} <Time iso={a.last_seen} /></p>
      <pre className="overflow-x-auto rounded-lg border border-border bg-card p-3 font-mono text-xs">{JSON.stringify(a.data, null, 2)}</pre>
      <section>
        <h3 className="mb-2 text-sm font-semibold">{t("findings")}</h3>
        <ul className={list}>
          {a.findings.map((f) => (
            <li key={f.id} className={item}>
              <SeverityBadge severity={f.severity} />
              <Link href={`/app/findings/${f.id}`} className="hover:underline">{f.title}</Link>
              <span className="ml-auto"><FindingStatusText status={f.status} /></span>
            </li>
          ))}
          {!a.findings.length && <li className={`${item} text-xs text-muted-foreground`}>{t("noFindings")}</li>}
        </ul>
      </section>
      <section>
        <h3 className="mb-2 text-sm font-semibold">{t("scans")}</h3>
        <ul className={`${list} text-xs`}>
          {a.scans.map((s) => (
            <li key={s.id} className={item}>
              <Link href={`/app/scans/${s.id}`} className="underline">{s.root_target.value}</Link>
              <StatusText status={s.status} />
              <span className="ml-auto text-subtle"><Time iso={s.created_at} /></span>
            </li>
          ))}
          {!a.scans.length && <li className={`${item} text-muted-foreground`}>{t("noScans")}</li>}
        </ul>
      </section>
    </div>
  );
}
