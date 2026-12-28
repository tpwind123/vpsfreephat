import type { Clip, CropMode, Settings } from "./types";

export const ASPECT: Record<string, number> = { "9:16": 9 / 16, "1:1": 1, "4:5": 4 / 5, "16:9": 16 / 9 };

/** Vị trí tâm khung cắt (0–1) tại giây `t` tính từ đầu clip — cùng cách nội suy với bản dựng thật. */
export function cropCenter(crop: Clip["crop"], t: number): number {
  const mode: CropMode = crop.mode ?? "auto";
  if (mode === "center") return 0.5;
  if (mode === "manual") return crop.x ?? 0.5;
  const keys = crop.keys ?? [];
  if (!keys.length) return 0.5;
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i++) {
    const [t1, c1] = keys[i];
    if (t < t1) {
      const [t0, c0] = keys[i - 1];
      return c0 + ((c1 - c0) * (t - t0)) / Math.max(0.001, t1 - t0);
    }
  }
  return keys[keys.length - 1][1];
}

/** Khung video đặt trong ô xem có kích thước w×h, theo % của ô. */
export function place(videoRatio: number, boxRatio: number, center: number) {
  if (videoRatio >= boxRatio) {
    const width = videoRatio / boxRatio;
    return { width: `${width * 100}%`, height: "100%", left: `${-Math.min(width - 1, Math.max(0, center * width - 0.5)) * 100}%`, top: "0%" };
  }
  const height = boxRatio / videoRatio;
  return { width: "100%", height: `${height * 100}%`, left: "0%", top: `${-Math.min(height - 1, Math.max(0, center * height - 0.5)) * 100}%` };
}
export const boxRatio = (aspect: Settings["export"]["aspect"], videoRatio: number) => (aspect === "source" ? videoRatio : ASPECT[aspect]);
