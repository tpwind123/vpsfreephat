import type { Job, JobStatus } from "./types";

export type Tone = "ok" | "warn" | "bad" | "info" | "muted";
export const JOB_STATUS: Record<JobStatus, [string, Tone]> = {
  queued: ["Đang chờ", "muted"], running: ["Đang chạy", "info"], paused: ["Tạm dừng", "warn"], interrupted: ["Bị gián đoạn", "warn"],
  done: ["Xong", "ok"], error: ["Lỗi", "bad"], cancelled: ["Đã hủy", "muted"],
};
export const PRODUCT_STATUS: Record<string, [string, Tone]> = {
  suggested: ["AI nhận diện", "info"], needs_review: ["Cần xác nhận", "warn"], confirmed: ["Đã xác nhận", "ok"], rejected: ["Đã bỏ", "muted"],
};
export const CLIP_STATUS: Record<string, [string, Tone]> = {
  draft: ["Chờ duyệt", "muted"], approved: ["Đã duyệt", "ok"], rejected: ["Đã loại", "bad"],
};
export const STAGE_STATUS: Record<string, [string, Tone]> = {
  pending: ["Chưa chạy", "muted"], running: ["Đang chạy", "info"], done: ["Xong", "ok"], error: ["Lỗi", "bad"], skipped: ["Bỏ qua", "muted"],
};
export const MODES: Record<string, string> = { speech: "lời nói", ocr: "chữ trên màn hình", visual: "hình ảnh", llm: "Ollama" };
export const SCORE_PARTS: Record<string, string> = {
  hook: "Mở đầu gây chú ý", product: "Nhắc tên sản phẩm sớm", benefit: "Nêu lợi ích", price: "Có giá / ưu đãi", cta: "Kêu gọi mua",
  density: "Lời nói liên tục", length: "Gần độ dài mong muốn", complete: "Trọn câu, trọn ý", chatter: "Lẫn tương tác ngoài lề",
};
export const jobTarget = (j: Job): string =>
  j.kind === "export" ? "/exports" : j.kind.startsWith("model") ? "/models" : j.kind === "analyze" || j.kind === "url_import" ? "/analysis" : "/jobs";
