"use client";

import { Star, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { api, fileUrl } from "@/lib/api";
import type { MasterFrame, RefImage } from "@/lib/types";

export function RefGallery({ images, roles, onChange }: { images: RefImage[]; roles: Record<string, string>; onChange: () => void }) {
  if (images.length === 0) return <p className="text-sm text-slate-500">Chưa có ảnh.</p>;
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
      {images.map((img) => (
        <div key={img.id} className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={fileUrl(img.url)} alt={img.role} className="aspect-[3/4] w-full object-cover" loading="lazy" />
          <div className="flex items-center justify-between gap-1 p-2">
            <div className="min-w-0">
              <Badge variant={img.is_primary ? "default" : "muted"}>{roles[img.role] ?? img.role}</Badge>
              <div className="mt-0.5 text-[11px] text-slate-400">{img.width}×{img.height}</div>
            </div>
            <div className="flex">
              {!img.is_primary && (
                <button title="Đặt làm ảnh chính" className="rounded p-1 text-slate-500 hover:bg-slate-100" onClick={async () => { await api.post(`/api/images/${img.id}/primary`); onChange(); }}>
                  <Star className="size-4" />
                </button>
              )}
              <button title="Xóa ảnh" className="rounded p-1 text-red-500 hover:bg-red-50" onClick={async () => { if (confirm("Xóa ảnh này khỏi máy?")) { await api.del(`/api/images/${img.id}`); onChange(); } }}>
                <Trash2 className="size-4" />
              </button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

export function MasterFrameGrid({ frames, onChange }: { frames: MasterFrame[]; onChange: () => void }) {
  if (frames.length === 0) return <p className="text-sm text-slate-500">Chưa có Master Reference Frame. Tạo ở trang Virtual Try-On hoặc Tạo video.</p>;
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
      {frames.map((m) => (
        <div key={m.id} className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={fileUrl(m.url)} alt="" className="aspect-[3/4] w-full object-cover" loading="lazy" />
          <div className="space-y-1 p-2">
            <Badge variant={m.source === "ai_tryon" ? "default" : "warning"}>{m.source_label}</Badge>
            <div className="flex items-center justify-between text-[11px] text-slate-500">
              <span>#{m.id} · {m.view_label}</span>
              <button className="text-red-500 hover:underline" onClick={async () => { if (confirm("Xóa Master Frame?")) { await api.del(`/api/master-frames/${m.id}`); onChange(); } }}>Xóa</button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
