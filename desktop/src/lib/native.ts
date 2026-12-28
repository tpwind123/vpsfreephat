import { isTauri } from "@tauri-apps/api/core";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { open } from "@tauri-apps/plugin-dialog";
import { openPath, openUrl, revealItemInDir } from "@tauri-apps/plugin-opener";

export const inApp = isTauri();
export const VIDEO_EXT = ["mp4", "mov", "mkv", "webm", "ts", "flv", "avi", "m4v"];

export async function pickVideos(): Promise<string[]> {
  if (!inApp) return [];
  const r = await open({ multiple: true, filters: [{ name: "Video", extensions: VIDEO_EXT }] });
  return r ?? [];
}
export async function pickFolder(defaultPath?: string): Promise<string | null> {
  return inApp ? await open({ directory: true, defaultPath }) : prompt("Đường dẫn thư mục:");
}
export async function pickFile(ext: string[]): Promise<string | null> {
  return inApp ? await open({ filters: [{ name: ext.join(", "), extensions: ext }] }) : prompt("Đường dẫn tệp:");
}
export const reveal = (p: string) => (inApp ? revealItemInDir(p) : Promise.resolve());
export const openFolder = (p: string) => (inApp ? openPath(p) : Promise.resolve());
export const openLink = (u: string) => (inApp ? openUrl(u) : Promise.resolve(void window.open(u, "_blank", "noopener")));

export function onFileDrop(cb: (paths: string[]) => void, hover: (on: boolean) => void): () => void {
  if (!inApp) return () => {};
  const un = getCurrentWebview().onDragDropEvent(({ payload: p }) => {
    if (p.type === "enter") hover(true);
    if (p.type === "leave") hover(false);
    if (p.type === "drop") { hover(false); cb(p.paths.filter((x) => VIDEO_EXT.includes(x.split(".").pop()?.toLowerCase() ?? ""))); }
  });
  return () => void un.then((f) => f());
}
