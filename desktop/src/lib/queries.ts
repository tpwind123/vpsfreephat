import { type QueryKey, QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { get } from "./api";
import { notify, showError } from "./store";
import type { CatalogItem, Clip, ExportRow, Hardware, Job, ModelInfo, Product, Project, ProjectDetail, Segment, Sentence, Settings, StorageInfo } from "./types";

export const client = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 1500, refetchOnWindowFocus: true } } });

const ACTIVE = ["queued", "running", "paused"];
export const isActive = (j: Job) => ACTIVE.includes(j.status);

export const useJobs = () =>
  useQuery({ queryKey: ["jobs"], queryFn: () => get<Job[]>("/api/jobs"), refetchInterval: (q) => (q.state.data?.some(isActive) ? 900 : 4000) });
export const useProjects = () => useQuery({ queryKey: ["projects"], queryFn: () => get<Project[]>("/api/projects") });
export const useProject = (id?: string | null) =>
  useQuery({ queryKey: ["project", id], queryFn: () => get<ProjectDetail>(`/api/projects/${id}`), enabled: !!id });
export const useProducts = (id?: string | null) =>
  useQuery({ queryKey: ["products", id], queryFn: () => get<Product[]>(`/api/projects/${id}/products`), enabled: !!id });
export const useSegments = (id?: string | null) =>
  useQuery({ queryKey: ["segments", id], queryFn: () => get<Segment[]>(`/api/projects/${id}/segments`), enabled: !!id });
export const useClips = (id?: string | null) =>
  useQuery({ queryKey: ["clips", id], queryFn: () => get<Clip[]>(`/api/projects/${id}/clips`), enabled: !!id });
export const useClip = (id?: string) => useQuery({ queryKey: ["clip", id], queryFn: () => get<Clip>(`/api/clips/${id}`), enabled: !!id });
export const useTranscript = (id?: string | null) =>
  useQuery({ queryKey: ["transcript", id], queryFn: () => get<{ model: string | null; device: string | null; sentences: Sentence[] }>(`/api/projects/${id}/transcript`), enabled: !!id });
export const useCatalog = () => useQuery({ queryKey: ["catalog"], queryFn: () => get<CatalogItem[]>("/api/catalog") });
export const useExports = () => useQuery({ queryKey: ["exports"], queryFn: () => get<ExportRow[]>("/api/exports") });
export const useModels = () => useQuery({ queryKey: ["models"], queryFn: () => get<{ dir: string; models: ModelInfo[] }>("/api/models") });
export const useHardware = () => useQuery({ queryKey: ["hardware"], queryFn: () => get<Hardware>("/api/hardware"), staleTime: 15000 });
export const useSettings = () => useQuery({ queryKey: ["settings"], queryFn: () => get<Settings>("/api/settings") });
export const useStorage = () => useQuery({ queryKey: ["storage"], queryFn: () => get<StorageInfo>("/api/storage") });

/** Thao tác ghi: báo lỗi tiếng Việt, thông báo xong và làm mới dữ liệu liên quan. */
export function useAct<A = void, R = unknown>(fn: (a: A) => Promise<R>, opt: { ok?: string; refresh?: QueryKey[]; done?: (r: R, a: A) => void } = {}) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onError: showError,
    onSuccess: async (r, a) => {
      if (opt.ok) notify(opt.ok);
      await Promise.all((opt.refresh ?? []).map((k) => qc.invalidateQueries({ queryKey: k })));
      opt.done?.(r, a);
    },
  });
}

/** Khi một tác vụ vừa kết thúc: làm mới màn hình đang xem và báo cho người dùng. */
export function useJobEvents() {
  const qc = useQueryClient();
  const { data } = useJobs();
  const seen = useRef<Map<string, string> | null>(null);
  const step = data?.find((j) => j.kind === "analyze" && j.status === "running");
  useEffect(() => { if (step) for (const k of ["project", "products", "segments", "clips"]) void qc.invalidateQueries({ queryKey: [k, step.project_id] }); }, [step?.id, step?.stage, step?.project_id, qc]);
  useEffect(() => {
    if (!data) return;
    const prev = seen.current;
    seen.current = new Map(data.map((j) => [j.id, j.status]));
    if (!prev) return;
    for (const j of data) {
      const was = prev.get(j.id);
      if (isActive(j) || (was !== undefined && !ACTIVE.includes(was))) continue;
      if (was === undefined && Date.now() - Date.parse(j.created_at) > 60000) continue;
      const keys: Record<string, string[]> = {
        analyze: ["project", "projects", "products", "segments", "clips", "transcript", "storage"], export: ["exports", "clips", "projects"],
        preview: ["clip"], proxy: ["project"], model_install: ["models", "hardware"], url_import: ["project", "projects"], storage_move: ["settings", "storage", "models"],
      };
      for (const k of keys[j.kind] ?? []) void qc.invalidateQueries({ queryKey: [k] });
      if (j.status === "error") showError(Object.assign(new Error(`${j.title}: ${j.error}`)));
      else if (j.status === "done" && j.kind !== "preview") notify(`Xong: ${j.title}`);
    }
  }, [data, qc]);
}
