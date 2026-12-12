"use client";

import { EmptyState } from "@/components/shared/empty-state";
import { Checkbox } from "@/components/ui/checkbox";
import { Crosshair, Eye, Globe, Network, Trash2, Zap } from "lucide-react";
import { Choice } from "@/components/shared/choice";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api/client";
import { useApiText } from "@/lib/api/use-api-text";
import { useMe, useScope } from "@/lib/api/hooks";
import type { ScopeInput } from "@/lib/types";

const empty: ScopeInput = { kind: "domain", value: "", active_allowed: false, authorization: "" };

export function ScopeManager() {
  const t = useTranslations("scope");
  const apiText = useApiText();
  const { data: scope, isLoading } = useScope();
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [f, setF] = useState<ScopeInput>(empty);
  const [err, setErr] = useState("");
  const admin = me?.role === "admin";
  const refresh = () => qc.invalidateQueries({ queryKey: ["scope"] });

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      await api.addScope(f);
      setF(empty);
      refresh();
    } catch (x) {
      setErr(x instanceof ApiError ? apiText(x.message) : t("generic"));
    }
  };
  const [confirming, setConfirming] = useState<string | null>(null);
  const remove = async (id: string) => {
    await api.removeScope(id).catch((x) => setErr(x instanceof ApiError ? apiText(x.message) : t("removeFailed")));
    refresh();
  };

  return (
    <div className="max-w-3xl space-y-8">
      {isLoading ? <p className="text-sm text-muted-foreground">{t("loading")}</p> : !scope?.length ? (
        <EmptyState icon={Crosshair}>{t("empty")}</EmptyState>
      ) : (
        <ul className="divide-y divide-border rounded-lg border border-border bg-card">
          {scope.map((s) => (
            <li key={s.id} className="flex items-start justify-between gap-4 px-4 py-3 text-sm">
              <div>
                <p className="flex flex-wrap items-center gap-2">
                  {s.kind === "domain" ? <Globe className="size-4 text-muted-foreground" aria-label={t("kind.domain")} /> : <Network className="size-4 text-muted-foreground" aria-label={t("kind.cidr")} />}
                  <span className="font-mono">{s.value}</span>
                  <span className={s.active_allowed ? "flex items-center gap-1 rounded border border-sev-medium/40 px-1.5 text-xs text-sev-medium" : "flex items-center gap-1 rounded border border-border-strong px-1.5 text-xs text-muted-foreground"}>
                    {s.active_allowed ? <Zap className="size-3" aria-hidden /> : <Eye className="size-3" aria-hidden />}
                    {s.active_allowed ? t("activeBadge") : t("passiveBadge")}
                  </span>
                </p>
                <p className="mt-1 text-xs text-muted-foreground">{s.authorization}</p>
              </div>
              {admin && (confirming === s.id ? (
                <span className="flex shrink-0 items-center gap-2 text-xs">
                  {t("confirm")}
                  <Button variant="destructive" size="sm" onClick={() => { setConfirming(null); remove(s.id); }}>{t("remove")}</Button>
                  <Button variant="ghost" size="sm" onClick={() => setConfirming(null)}>{t("keep")}</Button>
                </span>
              ) : (
                <button type="button" onClick={() => setConfirming(s.id)} aria-label={t("removeNamed", { value: s.value })} title={t("remove")} className="flex size-8 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-surface-2 hover:text-sev-critical">
                  <Trash2 className="size-4" />
                </button>
              ))}
            </li>
          ))}
        </ul>
      )}
      {admin && (
        <form onSubmit={add} data-tour="target-form" className="space-y-3 rounded-lg border border-border bg-card p-4">
          <h2 className="text-sm font-semibold">{t("addTitle")}</h2>
          <div className="flex flex-wrap gap-2">
            <Choice value={f.kind} onChange={(v) => setF({ ...f, kind: v as ScopeInput["kind"] })} label={t("kindLabel")} options={[{ value: "domain", label: t("kind.domain") }, { value: "cidr", label: t("kind.cidrOption") }]} />
            <Input value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })} placeholder={f.kind === "domain" ? "example.com" : "203.0.113.0/24"} className="max-w-xs" aria-label={t("value")} />
          </div>
          <label className="flex flex-col gap-1.5 text-sm">
            {t("whoAllowed")}
            <Input value={f.authorization} onChange={(e) => setF({ ...f, authorization: e.target.value })} placeholder={t("whoPlaceholder")} />
          </label>
          <label className="flex items-center gap-2 text-sm" title={t("activeTitle")}>
            <Checkbox checked={f.active_allowed} onCheckedChange={(checked) => setF({ ...f, active_allowed: checked })} />
            <Zap className="size-4 text-sev-medium" aria-hidden /> {t("active")}
            <span className="text-muted-foreground">· {t("sendsTraffic")}</span>
          </label>
          {err && <p role="alert" className="text-sm text-sev-critical">{err}</p>}
          <Button type="submit" disabled={!f.value.trim() || !f.authorization.trim()}>{t("add")}</Button>
        </form>
      )}
    </div>
  );
}
