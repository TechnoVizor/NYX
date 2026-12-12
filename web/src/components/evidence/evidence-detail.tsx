"use client";

import Link from "next/link";
import { useEffect } from "react";
import { CopyButton } from "@/components/shared/copy-button";
import { PluginTile } from "@/components/shared/plugin-tile";
import { Time } from "@/components/shared/time";
import { SeverityBadge } from "@/components/findings/severity-badge";
import { useEvidence } from "@/lib/api/hooks";
import { size } from "@/lib/format";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-4">
      <dt className="w-36 shrink-0 text-xs text-muted-foreground">{label}</dt>
      <dd className="min-w-0 break-all font-mono text-xs">{children}</dd>
    </div>
  );
}

/** Brief §23: what produced this output, its hash, and the output itself with secrets masked. `line` marks a finding's event. */
export function EvidenceDetail({ id, line }: { id: string; line?: number }) {
  const { data: e, error } = useEvidence(id);
  useEffect(() => {
    if (e && line) document.getElementById(`L${line}`)?.scrollIntoView({ block: "center" });
  }, [e, line]);
  if (error) return <p role="alert" className="text-sm text-sev-critical">{error.message}</p>;
  if (!e) return <p className="text-sm text-muted-foreground">Loading the evidence…</p>;
  const lines = e.content?.replace(/\n$/, "").split("\n") ?? [];
  return (
    <div className="flex max-w-5xl flex-col gap-8">
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3"><PluginTile id={e.plugin_id} withName /><span className="text-xs text-muted-foreground">v{e.plugin_version}</span></div>
        <h1 className="text-2xl font-semibold">Evidence</h1>
        <div className="flex items-center gap-2"><p className="break-all font-mono text-xs">sha256:{e.sha256}</p><CopyButton text={e.sha256} label="Copy the hash" /></div>
      </header>
      <dl className="flex flex-col gap-2 rounded-lg border border-border bg-card p-4">
        <Field label="Stored"><Time iso={e.created_at} /></Field>
        <Field label="Source plugin">{e.plugin_id} {e.plugin_version}</Field>
        <Field label="Image digest">{e.image_digest ?? "—"}</Field>
        <Field label="Targets">{e.source_targets.map((t) => t.value).join(", ")}</Field>
        <Field label="Run">{e.run_status ?? "—"}{e.metadata.exit_code != null && `, exit ${e.metadata.exit_code}`}</Field>
        <Field label="Object">{e.object_key} · {e.content_type} · {size(e.size)}</Field>
        {e.scan_id && <Field label="Scan"><Link href={`/app/scans/${e.scan_id}/evidence`} className="underline">Open the scan&apos;s evidence</Link></Field>}
      </dl>
      {e.findings_list.length > 0 && (
        <section className="flex flex-col gap-2">
          <h2 className="text-sm font-semibold">Backs {e.findings_list.length} finding{e.findings_list.length === 1 ? "" : "s"}</h2>
          <ul className="rounded-lg border border-border bg-card text-sm">
            {e.findings_list.map((f) => (
              <li key={f.id} className="flex items-center gap-3 border-b border-border px-4 py-2 last:border-0">
                <SeverityBadge severity={f.severity} />
                <Link href={`/app/findings/${f.id}`} className="min-w-0 truncate hover:underline">{f.title}</Link>
                <a href={`#L${f.event_seq}`} className="ml-auto font-mono text-xs text-muted-foreground hover:underline">line {f.event_seq}</a>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section className="flex flex-col gap-2">
        <h2 className="text-sm font-semibold">Raw output</h2>
        <p className="text-xs text-subtle">
          {e.masked ? `${e.masked} secret${e.masked === 1 ? "" : "s"} masked. The stored object keeps the raw bytes; the hash covers them.` : "No secrets recognised."}
          {e.truncated && " Showing the first 1 MB."}
        </p>
        {e.content_error ? <p role="alert" className="text-sm text-sev-critical">{e.content_error}</p> : (
          <div className="max-h-[70vh] overflow-auto rounded-lg border border-border bg-card py-2 font-mono text-xs">
            {lines.map((l, i) => (
              <div key={i} id={`L${i + 1}`} className={`flex gap-4 px-3 ${line === i + 1 ? "bg-brand-soft" : ""}`}>
                <span className="w-10 shrink-0 select-none text-right text-subtle">{i + 1}</span>
                <span className="whitespace-pre-wrap break-all">{l}</span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
