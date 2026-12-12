export type RefImage = {
  id: number;
  owner_type: "talent" | "product";
  owner_id: number;
  role: string;
  url: string;
  width: number;
  height: number;
  size_bytes: number;
  original_filename: string;
  is_primary: boolean;
};

export type MasterFrame = {
  id: number;
  talent_id: number | null;
  product_id: number | null;
  generated_image_id: number | null;
  source: "ai_tryon" | "manual_upload";
  source_label: string;
  view_label: string;
  url: string;
  width: number;
  height: number;
  confirmed: boolean;
  notes: string;
  created_at: string;
};

export type Talent = {
  id: number;
  name: string;
  category: string;
  notes: string;
  rights_confirmed: boolean;
  image_count: number;
  cover_url: string | null;
  identity: {
    hair_style: string;
    skin_tone: string;
    distinguishing_features: string;
    has_face_embedding: boolean;
    embedding_status: string;
  };
  images?: RefImage[];
  master_frames?: MasterFrame[];
  identity_checklist?: { role: string; label: string; ok: boolean }[];
};

export type Product = {
  id: number;
  name: string;
  category: string;
  category_label: string;
  description: string;
  affiliate_url: string;
  price_text: string;
  tags: string[];
  image_count: number;
  cover_url: string | null;
  reference: Record<string, string>;
  back_view_known: boolean;
  images?: RefImage[];
  master_frames?: MasterFrame[];
  warnings?: string[];
};

export type Job = {
  id: number;
  type: string;
  status: "queued" | "paused" | "running" | "completed" | "failed" | "cancelled";
  resource: string;
  title: string;
  progress: number;
  message: string;
  payload: Record<string, unknown>;
  result: Record<string, unknown>;
  error: string;
  attempts: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  duration_s: number | null;
};

export type GeneratedImage = {
  id: number;
  job_id: number | null;
  talent_id: number | null;
  product_id: number | null;
  engine: string;
  model_key: string;
  workflow_key: string;
  seed: number | null;
  url: string;
  width: number;
  height: number;
  favorite: boolean;
  created_at: string;
};

export type Scene = {
  id: number;
  order_index: number;
  kind: string;
  source_type: string;
  source_id: number;
  motion: string;
  duration_s: number;
  text: string;
  status: string;
  qc_status: string;
  url: string | null;
};

export type Video = {
  id: number;
  title: string;
  kind: "photo_motion" | "ai_generated";
  kind_label: string;
  status: string;
  settings: Record<string, unknown>;
  url: string | null;
  thumbnail_url: string | null;
  duration_s: number;
  width: number;
  height: number;
  size_bytes: number;
  render_seconds: number;
  job_id: number | null;
  created_at: string;
  scenes?: Scene[];
};

export type EngineStatus = {
  ok?: boolean;
  online?: boolean;
  label: string;
  version?: string | null;
  error?: string;
  [k: string]: unknown;
};
