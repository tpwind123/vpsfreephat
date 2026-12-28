export type JobStatus = "queued" | "running" | "paused" | "interrupted" | "done" | "error" | "cancelled";

export interface Job {
  id: string; kind: string; title: string; project_id: string | null; project_name?: string | null;
  payload: Record<string, unknown>; status: JobStatus; progress: number; stage: string; message: string;
  error: string; error_code: string; hint: string; attempts: number; degrade: number;
  result: Record<string, any>; created_at: string; started_at: string | null; finished_at: string | null;
}
export interface Stage { id: string; label: string; status: string; metrics: Record<string, any>; error: string }
export interface MediaInfo {
  duration?: number; web_playable?: boolean;
  video?: { codec: string; width: number; height: number; fps: number } | null;
  audio?: { codec: string; sample_rate: number; channels: number } | null;
}
export interface Project {
  id: string; name: string; status: string; source_path: string; source_managed: boolean; source_size: number; duration: number;
  media_info: MediaInfo; settings: Partial<Settings>; catalog_ids: string[]; created_at: string; updated_at: string;
  source_exists: boolean; products: number; clips: number; approved: number; review: number; exports: number;
}
export interface ProjectDetail extends Project {
  stages: Stage[]; has_proxy: boolean; playable: boolean;
  effective_settings: Pick<Settings, "analysis" | "export" | "subtitle">;
}
export interface Quote { t: number; text: string }
export interface Product {
  id: string; name: string; key: string; aliases: string[]; status: "suggested" | "needs_review" | "confirmed" | "rejected";
  source: string; confidence: number; thumb_time: number; clips: number;
  evidence: { category?: string; origin?: string; mentions?: number; ocr_hits?: number; modes?: string[]; total_seconds?: number; quotes?: Quote[] };
}
export interface Segment {
  id: string; product_id: string | null; start: number; end: number; confidence: number; needs_review: boolean; locked: boolean;
  evidence: { mentions?: number; ocr_hits?: number; modes?: string[]; rival?: string | null; quotes?: Quote[] };
}
export interface Cue { start: number; end: number; text: string }
export type CropMode = "auto" | "center" | "manual" | "fit";
export interface Clip {
  id: string; project_id: string; product_id: string | null; title: string; tags: string[]; start: number; end: number;
  score: number; score_parts: Record<string, number>; status: "draft" | "approved" | "rejected"; needs_review: boolean;
  user_edited: boolean; text: string; cues?: Cue[]; cues_edited: boolean; exported?: boolean; preview_fp: string;
  crop: { mode?: CropMode; x?: number; tracked?: number; keys?: [number, number][] }; style: Partial<SubtitleStyle>; updated_at: string;
}
export interface Sentence { i: number; start: number; end: number; text: string; conf: number }
export interface ExportRow {
  id: string; clip_id: string | null; project_id: string | null; project_name: string | null; title: string; path: string;
  size: number; reused: boolean; exists: boolean; created_at: string;
}
export interface CatalogItem {
  id: string; name: string; aliases: string[]; category: string; price: string; url: string; notes: string; used: number;
}
export interface SubtitleStyle {
  enabled: boolean; font: string; size: number; color: string; outline_color: string; outline: number; margin_v: number; uppercase: boolean;
}
export interface Settings {
  workspace_dir: string; models_dir: string; export_dir: string;
  performance: "auto" | "eco" | "balanced" | "quality"; device: "auto" | "cpu" | "cuda"; theme: "dark" | "light" | "system";
  ollama_url: string; ollama_model: string; subtitle: SubtitleStyle;
  analysis: {
    language: string; whisper_model: string; frame_interval: number; ocr_interval: number; clip_min: number; clip_target: number;
    clip_max: number; clips_per_product: number; review_threshold: number; use_ollama: boolean;
  };
  export: {
    aspect: "9:16" | "1:1" | "4:5" | "16:9" | "source"; height: number; fps: number; crf: number; preset: string;
    normalize_audio: boolean; burn_subtitles: boolean; write_srt: boolean; encoder: "auto" | "x264" | "nvenc";
  };
}
export interface Hardware {
  os: string; cpu: { name: string; cores: number; threads: number }; ram: { total: number; available: number };
  gpus: { name: string; vram: number; vram_free: number; driver: string }[]; cuda: { available: boolean; reason: string }; nvenc: boolean;
  disks: Record<string, { path: string; total: number; free: number }>;
  profile: { mode: string; device: string; whisper_model: string; compute_type: string; reason: string; ai_jobs: number; render_jobs: number };
  recommended_model: string;
}
export interface ModelInfo {
  id: string; name: string; kind: string; engine: string; version: string; license: string; description: string; size: number;
  bundled: boolean; installed: boolean; installed_version: string | null; update_available: boolean; requires: string[]; path: string;
  compat: { level: "ok" | "slow" | "no"; text: string };
}
export interface StorageInfo {
  locations: Record<"workspace" | "models" | "exports", { path: string; size: number; free: number }>;
  projects: { id: string; name: string; total: number; temp: number; source_managed: boolean; source_exists: boolean }[];
  orphans: { count: number; size: number }; database: number; logs: number;
}
