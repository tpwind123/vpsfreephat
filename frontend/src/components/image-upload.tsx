"use client";

import { Upload } from "lucide-react";
import { useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { Spinner } from "./common";

/** Drag & drop / click to pick image files. Calls onFiles with the chosen files. */
export function ImageDrop({
  onFiles, busy, label = "Kéo thả ảnh vào đây hoặc bấm để chọn", accept = "image/jpeg,image/png,image/webp", multiple = true,
}: {
  onFiles: (files: File[]) => void; busy?: boolean; label?: string; accept?: string; multiple?: boolean;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    <div
      onClick={() => !busy && ref.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        if (!busy) onFiles(Array.from(e.dataTransfer.files));
      }}
      className={cn(
        "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-4 py-8 text-center text-sm transition-colors",
        over ? "border-indigo-500 bg-indigo-50" : "border-slate-300 bg-slate-50 hover:border-indigo-400",
        busy && "cursor-wait opacity-70",
      )}
    >
      {busy ? <Spinner className="size-6 text-indigo-600" /> : <Upload className="size-6 text-indigo-600" />}
      <div className="font-medium text-slate-700">{busy ? "Đang tải lên..." : label}</div>
      <div className="text-xs text-slate-500">JPG, PNG, WEBP · tối đa 25 MB · ảnh lưu trên máy bạn</div>
      <input
        ref={ref}
        type="file"
        hidden
        accept={accept}
        multiple={multiple}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (files.length) onFiles(files);
        }}
      />
    </div>
  );
}
