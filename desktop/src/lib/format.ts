export function clock(t: number, tenths = false): string {
  const total = tenths ? Math.round(Math.max(0, t) * 10) / 10 : Math.floor(Math.max(0, t));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const ss = tenths ? s.toFixed(1).padStart(4, "0") : String(s).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}
export function length(t: number): string {
  if (t < 60) return `${Math.round(t)} giây`;
  const m = Math.round(t / 60);
  return m < 60 ? `${m} phút` : `${Math.floor(m / 60)} giờ ${m % 60} phút`;
}
export function bytes(n: number): string {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(i > 1 ? 1 : 0).replace(".", ",")} ${units[i]}`;
}
export function when(iso: string): string {
  return new Date(iso).toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}
/** Thời gian còn lại ước theo tốc độ hiện tại; chỉ hiện khi đủ dữ liệu để không đoán bừa. */
export function eta(startedAt: string | null, progress: number, now = Date.now()): string {
  if (!startedAt || progress < 0.05) return "";
  const used = (now - Date.parse(startedAt)) / 1000;
  return used < 15 ? "" : `còn khoảng ${length((used * (1 - progress)) / progress)}`;
}
const PALETTE = ["#ff8f5e", "#5bb8f5", "#63c98f", "#e6b450", "#c08cf0", "#f07ba8", "#4fc4c0", "#a3b84a", "#8d9bf5", "#d99a6c"];
export const productColor = (i: number) => (i < 0 ? "#7b8494" : PALETTE[i % PALETTE.length]);
export function parseClock(s: string): number | null {
  const parts = s.trim().replace(",", ".").split(":");
  if (!parts.length || parts.length > 3 || parts.some((p) => !/^\d+(\.\d+)?$/.test(p))) return null;
  return parts.reduce((a, p) => a * 60 + Number(p), 0);
}
