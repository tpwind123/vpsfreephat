import { create } from "zustand";
import { persist } from "zustand/middleware";
import { ApiError } from "./api";

interface Toast { id: number; kind: "ok" | "bad" | "info"; text: string; hint?: string }
interface UI {
  projectId: string | null;
  setProject: (id: string | null) => void;
  dropped: string[];
  setDropped: (files: string[]) => void;
}
export const useUI = create<UI>()(persist(
  (set) => ({ projectId: null, setProject: (projectId) => set({ projectId }), dropped: [], setDropped: (dropped) => set({ dropped }) }),
  { name: "aivc-ui", partialize: (s) => ({ projectId: s.projectId }) },
));

interface Toasts { items: Toast[]; push: (t: Omit<Toast, "id">) => void; close: (id: number) => void }
let seq = 0;
export const useToasts = create<Toasts>()((set) => ({
  items: [],
  push: (t) => {
    const id = ++seq;
    set((s) => ({ items: [...s.items.filter((x) => x.text !== t.text), { ...t, id }].slice(-4) }));
    setTimeout(() => set((s) => ({ items: s.items.filter((x) => x.id !== id) })), t.kind === "bad" ? 9000 : 4000);
  },
  close: (id) => set((s) => ({ items: s.items.filter((x) => x.id !== id) })),
}));
export const notify = (text: string, kind: Toast["kind"] = "ok") => useToasts.getState().push({ kind, text });
export function showError(e: unknown): void {
  const err = e instanceof ApiError ? e : new ApiError(e instanceof Error ? e.message : String(e));
  useToasts.getState().push({ kind: "bad", text: err.message, hint: err.hint });
}
