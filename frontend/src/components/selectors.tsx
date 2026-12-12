"use client";

import { Select } from "@/components/ui/input";
import { useApi } from "@/lib/hooks";
import type { Product, RefImage, Talent } from "@/lib/types";
import { Thumb } from "./common";

export function TalentProductPicker({ talentId, productId, onTalent, onProduct }: {
  talentId: number | null; productId: number | null; onTalent: (id: number | null) => void; onProduct: (id: number | null) => void;
}) {
  const { data: talents } = useApi<Talent[]>("/api/talents");
  const { data: products } = useApi<Product[]>("/api/products");
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div>
        <div className="mb-1.5 text-sm font-medium text-slate-700">Người mẫu</div>
        <Select value={talentId ?? ""} onChange={(e) => onTalent(e.target.value ? Number(e.target.value) : null)}>
          <option value="">– Chọn người mẫu –</option>
          {talents?.map((t) => <option key={t.id} value={t.id}>{t.name} ({t.image_count} ảnh)</option>)}
        </Select>
      </div>
      <div>
        <div className="mb-1.5 text-sm font-medium text-slate-700">Sản phẩm</div>
        <Select value={productId ?? ""} onChange={(e) => onProduct(e.target.value ? Number(e.target.value) : null)}>
          <option value="">– Chọn sản phẩm –</option>
          {products?.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.category_label}</option>)}
        </Select>
      </div>
    </div>
  );
}

export function ImagePicker({ images, value, onChange, roles }: {
  images: RefImage[]; value: number | null; onChange: (id: number) => void; roles?: Record<string, string>;
}) {
  if (!images.length) return <p className="text-sm text-slate-500">Chưa có ảnh – hãy tải ảnh lên trước.</p>;
  return (
    <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 md:grid-cols-6">
      {images.map((img) => (
        <div key={img.id}>
          <Thumb url={img.url} selected={value === img.id} onClick={() => onChange(img.id)} />
          <div className="mt-0.5 truncate text-center text-[11px] text-slate-500">{roles?.[img.role] ?? img.role}</div>
        </div>
      ))}
    </div>
  );
}
