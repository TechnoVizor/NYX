"use client";

import { Choice } from "@/components/shared/choice";
import { useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useStatusName } from "@/components/scans/scan-status";
import { api, ApiError } from "@/lib/api/client";
import { useApiText } from "@/lib/api/use-api-text";
import { useRun, useRunEvents, useScope } from "@/lib/api/hooks";
import { type PluginDetail, type PluginEvent, type TargetType } from "@/lib/types";
import { cn } from "@/lib/utils";

const live = (s?: string) => s === "PENDING" || s === "RUNNING";

export function RunPanel({ plugin }: { plugin: PluginDetail }) {
  const t = useTranslations("runPanel");
  const tt = useTranslations("targetType");
  const apiText = useApiText();
  const statusName = useStatusName();
  const { data: scope } = useScope();
  const qc = useQueryClient();
  const accepts = plugin.manifest.io.accepts;
  const [type, setType] = useState<TargetType>(accepts[0]);
  const [value, setValue] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [runId, setRunId] = useState<string | null>(null);
  const { data: run } = useRun(runId);
  const { data: events } = useRunEvents(runId, live(run?.status) || !run);
  const finished = !!run && !live(run.status);

  // Once the run settles: one last fetch of its events (polling stops with the status) and a fresh "Recent runs".
  useEffect(() => {
    if (!finished) return;
    qc.invalidateQueries({ queryKey: ["runs", runId, "events"] });
    qc.invalidateQueries({ queryKey: ["plugins", plugin.id] });
  }, [finished, qc, plugin.id, runId]);

  const suggestions = useMemo(() => (scope ?? []).filter((s) => s.kind === "domain").map((s) => s.value), [scope]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      const r = await api.startRun(plugin.id, { type, value: value.trim() });
      setRunId(r.id);
      qc.invalidateQueries({ queryKey: ["plugins", plugin.id] });
    } catch (x) {
      setErr(x instanceof ApiError ? apiText(x.message) : t("generic"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="rounded-lg border border-border bg-card p-5">
      <h2 className="text-sm font-semibold">{t("title")}</h2>
      <p className="mt-1 text-xs text-muted-foreground">{t("scopeOnly")} {plugin.risk_level !== "passive" && t("activeNote")}</p>
      <form onSubmit={submit} className="mt-4 flex flex-wrap items-center gap-2">
        <Choice value={type} onChange={(v) => setType(v as TargetType)} label={t("targetType")} options={accepts.map((a) => ({ value: a, label: tt(a) }))} />
        <Input list="scope-domains" value={value} onChange={(e) => setValue(e.target.value)} placeholder={suggestions[0] ?? "example.com"} className="max-w-xs" aria-label={t("target")} />
        <datalist id="scope-domains">{suggestions.map((s) => <option key={s} value={s} />)}</datalist>
        <Button type="submit" disabled={busy || !value.trim()}>{busy ? t("starting") : t("run")}</Button>
      </form>
      {err && <p role="alert" className="mt-2 text-sm text-sev-critical">{err}</p>}
      {run && (
        <div className="mt-5">
          <p className="text-xs text-subtle">
            <span className={cn(run.status === "SUCCEEDED" ? "text-sev-low" : live(run.status) ? "text-sev-medium" : "text-sev-critical")}>{statusName(run.status)}</span>
            {" · "}{run.target.value}{" · "}{t("events", { count: run.event_count })}{run.error && <> · <span className="text-sev-critical">{apiText(run.error)}</span></>}
          </p>
          <EventList events={events ?? []} />
        </div>
      )}
    </section>
  );
}

export function EventList({ events }: { events: PluginEvent[] }) {
  const t = useTranslations("runPanel");
  if (!events.length) return null;
  return (
    <ol className="mt-3 max-h-96 overflow-y-auto rounded-md border border-border font-mono text-xs">
      {events.map((e) => {
        const d = e.payload.data ?? {};
        const text = e.type === "asset" ? `${d.kind} ${d.value}` : e.type === "relation" ? `${d.from} → ${d.kind} → ${d.to}` : e.type === "log" ? String(d.message) : e.type === "progress" ? `${d.percent}%` : JSON.stringify(d).slice(0, 160);
        return (
          <li key={e.seq} className={cn("flex gap-3 border-b border-border px-3 py-1.5 last:border-0", !e.valid && "bg-sev-critical/10", (e.type === "log" || e.type === "progress") && "text-subtle")}>
            <span className="w-16 shrink-0 text-subtle">{e.valid ? e.type : t("invalid")}</span>
            <span className="break-all">{e.valid ? text : (e.payload.raw ?? JSON.stringify(e.payload)).slice(0, 200)}</span>
          </li>
        );
      })}
    </ol>
  );
}
