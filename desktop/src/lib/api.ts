import { invoke, isTauri } from "@tauri-apps/api/core";

export class ApiError extends Error {
  constructor(message: string, readonly code = "network", readonly hint = "", readonly status = 0) {
    super(message);
  }
}
interface Backend { port: number; token: string }
let backend: Backend | null = null;

/** Trong app: hỏi vỏ Tauri. Khi phát triển trên trình duyệt: ?port=&token= của `python -m aivc serve`. */
export async function connect(): Promise<void> {
  if (isTauri()) {
    backend = await invoke<Backend>("backend_info");
    return;
  }
  const q = new URLSearchParams(location.search);
  if (q.get("port")) sessionStorage.setItem("aivc", JSON.stringify({ port: Number(q.get("port")), token: q.get("token") ?? "" }));
  const saved = sessionStorage.getItem("aivc");
  if (!saved) throw new ApiError("Chưa kết nối backend. Mở trang kèm ?port=…&token=… của lệnh `python -m aivc serve`.");
  backend = JSON.parse(saved) as Backend;
}
/** Backend chết thì vỏ Tauri bật lại với cổng mới; gộp các yêu cầu đồng thời thành một lần nối. */
let pending: Promise<void> | null = null;
const reconnect = () => (pending ??= connect().finally(() => { pending = null; }));
const base = () => `http://127.0.0.1:${backend?.port}`;

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  if (!backend) throw new ApiError("Chưa kết nối backend.");
  const send = () => fetch(base() + path, {
    method,
    headers: { Authorization: `Bearer ${backend?.token}`, ...(body !== undefined && { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let r: Response;
  try {
    r = await send();
  } catch {
    try {
      if (!isTauri()) throw new Error("trình duyệt");
      await reconnect();
      if (method !== "GET") throw new Error("không tự gửi lại thao tác ghi");
      r = await send();
    } catch {
      throw new ApiError("Mất kết nối với bộ xử lý video.", "network", "Ứng dụng đang tự khởi động lại bộ xử lý. Thử lại sau vài giây.");
    }
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiError(data.message ?? `Lỗi HTTP ${r.status}`, data.code, data.hint ?? "", r.status);
  return data as T;
}
export const get = <T,>(p: string) => api<T>("GET", p);
export const post = <T,>(p: string, b: unknown = {}) => api<T>("POST", p, b);
export const patch = <T,>(p: string, b: unknown) => api<T>("PATCH", p, b);
export const put = <T,>(p: string, b: unknown) => api<T>("PUT", p, b);
export const del = <T,>(p: string) => api<T>("DELETE", p);

export function media(path: string, params: Record<string, string | number> = {}): string {
  const q = new URLSearchParams({ ...Object.fromEntries(Object.entries(params).map(([k, v]) => [k, String(v)])), token: backend?.token ?? "" });
  return `${base()}/media/${path}?${q}`;
}
