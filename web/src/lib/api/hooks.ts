"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { scanFinal, type FindingFilters, type Page, type RunStatus, type ScanStatus } from "@/lib/types";

export const scanLive = (s?: ScanStatus) => !!s && !scanFinal.includes(s);

export const useScans = () => useQuery({ queryKey: ["scans"], queryFn: api.listScans, refetchInterval: 5000 });
export const useScan = (id: string) =>
  useQuery({ queryKey: ["scans", id], queryFn: () => api.getScan(id), refetchInterval: (q) => (scanLive(q.state.data?.status) ? 2000 : false) });
export const useScanRuns = (id: string, polling: boolean) =>
  useQuery({ queryKey: ["scans", id, "runs"], queryFn: () => api.scanRuns(id), refetchInterval: polling ? 2000 : false });
// ponytail: first 500 targets only; page with ?after= when scans routinely find more.
export const useScanTargets = (id: string, polling: boolean) =>
  useQuery({ queryKey: ["scans", id, "targets"], queryFn: () => api.scanTargets(id), refetchInterval: polling ? 2000 : false });
const nextAfter = <T,>(last: Page<T>, pages: Page<T>[]) => {
  const loaded = pages.reduce((n, p) => n + p.items.length, 0);
  return loaded < last.total ? loaded : undefined;
};
export const useFindings = (f: FindingFilters) =>
  useInfiniteQuery({ queryKey: ["findings", f], queryFn: ({ pageParam }) => api.listFindings(f, pageParam), initialPageParam: 0, getNextPageParam: nextAfter });
export const useFinding = (id: string) => useQuery({ queryKey: ["findings", "one", id], queryFn: () => api.getFinding(id) });
export const useAssets = (f: { kind?: string; q?: string }) =>
  useInfiniteQuery({ queryKey: ["assets", f], queryFn: ({ pageParam }) => api.listAssets(f, pageParam), initialPageParam: 0, getNextPageParam: nextAfter });
export const useAsset = (id: string | null) => useQuery({ queryKey: ["assets", "one", id], queryFn: () => api.getAsset(id!), enabled: !!id });
// ponytail: newest 500 runs' evidence only; page it when scans routinely run more batches than that.
export const useScanEvidence = (scanId: string, polling: boolean) =>
  useQuery({ queryKey: ["evidence", "scan", scanId], queryFn: () => api.listEvidence(scanId), refetchInterval: polling ? 3000 : false });
export const useEvidence = (id: string) => useQuery({ queryKey: ["evidence", "one", id], queryFn: () => api.getEvidence(id) });
export const useDashboard = () => useQuery({ queryKey: ["dashboard"], queryFn: api.dashboard, refetchInterval: 15000 });
export const useProfiles = () => useQuery({ queryKey: ["profiles"], queryFn: api.listProfiles });
export const useMe = () => useQuery({ queryKey: ["me"], queryFn: api.me, retry: false, staleTime: Infinity });

const live = (s?: RunStatus) => s === "PENDING" || s === "RUNNING";

export const usePlugins = () => useQuery({ queryKey: ["plugins"], queryFn: api.listPlugins });
/** "Nuclei", not "projectdiscovery.nuclei"; falls back to the id's last part while plugins load. */
export const usePluginName = () => {
  const { data } = usePlugins();
  return (id: string) => data?.find((p) => p.id === id)?.name ?? id.split(".").pop() ?? id;
};
export const usePlugin = (id: string) => useQuery({ queryKey: ["plugins", id], queryFn: () => api.getPlugin(id) });
export const useRun = (id: string | null) =>
  useQuery({ queryKey: ["runs", id], queryFn: () => api.getRun(id!), enabled: !!id, refetchInterval: (q) => (live(q.state.data?.status) ? 1000 : false) });
// ponytail: refetches the whole event list (≤500) each second; switch to ?after=<seq> paging if runs grow past that.
export const useRunEvents = (id: string | null, polling: boolean) =>
  useQuery({ queryKey: ["runs", id, "events"], queryFn: () => api.runEvents(id!), enabled: !!id, refetchInterval: polling ? 1000 : false });
export const useScope = () => useQuery({ queryKey: ["scope"], queryFn: api.listScope });
