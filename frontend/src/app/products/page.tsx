"use client";

import { ArrowLeft, Plus, Save, Shirt, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { EmptyState, ErrorBox, Loading, PageHeader, Thumb } from "@/components/common";
import { ImageDrop } from "@/components/image-upload";
import { MasterFrameGrid, RefGallery } from "@/components/ref-gallery";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { Product } from "@/lib/types";

type Cats = { categories: Record<string, string>; roles: Record<string, string> };
const REF_LABELS: Record<string, string> = {
  colors: "Màu sắc", pattern: "Họa tiết", material: "Chất liệu (chỉ khi người bán ghi rõ)", logo: "Logo", silhouette: "Kiểu dáng",
  collar: "Cổ áo", sleeves: "Tay áo", length: "Chiều dài", pockets: "Túi", zipper: "Khóa kéo", buttons: "Cúc áo",
};

function ProductForm({ initial, cats, onSaved }: { initial?: Product; cats: Cats; onSaved: (p: Product) => void }) {
  const [f, setF] = useState({
    name: initial?.name ?? "", category: initial?.category ?? "ao_thun", description: initial?.description ?? "",
    affiliate_url: initial?.affiliate_url ?? "", price_text: initial?.price_text ?? "", tags: (initial?.tags ?? []).join(", "),
  });
  const [ref, setRef] = useState<Record<string, string>>(initial?.reference ?? Object.fromEntries(Object.keys(REF_LABELS).map((k) => [k, ""])));
  const act = useAction();
  return (
    <div className="space-y-3">
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Tên sản phẩm"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Danh mục"><Select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{Object.entries(cats.categories).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Link affiliate"><Input value={f.affiliate_url} onChange={(e) => setF({ ...f, affiliate_url: e.target.value })} placeholder="https://..." /></Field>
        <Field label="Giá (tùy chọn)"><Input value={f.price_text} onChange={(e) => setF({ ...f, price_text: e.target.value })} placeholder="VD: 299.000đ" /></Field>
      </div>
      <Field label="Mô tả (từ người bán)" hint="Ứng dụng không tự bịa thông số. Chỉ nhập thông tin có thật."><Textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
      <Field label="Tag (phân cách bằng dấu phẩy)"><Input value={f.tags} onChange={(e) => setF({ ...f, tags: e.target.value })} /></Field>
      <div>
        <div className="mb-2 text-sm font-semibold text-slate-700">Product Reference Profile <span className="font-normal text-slate-500">– đặc điểm cần giữ đúng trong video</span></div>
        <div className="grid gap-3 md:grid-cols-3">
          {Object.entries(REF_LABELS).map(([k, l]) => <Field key={k} label={l}><Input value={ref[k] ?? ""} onChange={(e) => setRef({ ...ref, [k]: e.target.value })} /></Field>)}
        </div>
      </div>
      <ErrorBox error={act.error} />
      <Button disabled={act.busy || !f.name.trim()} onClick={() => act.run(async () => {
        const body = { ...f, tags: f.tags.split(",").map((t) => t.trim()).filter(Boolean), reference: ref };
        onSaved(initial ? await api.patch<Product>(`/api/products/${initial.id}`, body) : await api.post<Product>("/api/products", body));
      })}><Save />{initial ? "Lưu thay đổi" : "Tạo sản phẩm"}</Button>
    </div>
  );
}

function ProductDetail({ id, cats }: { id: number; cats: Cats }) {
  const router = useRouter();
  const { data: p, error, reload } = useApi<Product>(`/api/products/${id}`);
  const [role, setRole] = useState("front");
  const up = useAction();
  if (error) return <ErrorBox error={error} />;
  if (!p) return <Loading />;
  return (
    <div>
      <PageHeader title={p.name} description={p.category_label}
        actions={<>
          <Link href="/products/"><Button variant="outline"><ArrowLeft />Danh sách</Button></Link>
          <Button variant="destructive" onClick={async () => { if (confirm("Xóa sản phẩm và ảnh liên quan khỏi máy?")) { await api.del(`/api/products/${id}`); router.push("/products/"); } }}><Trash2 />Xóa</Button>
        </>} />
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <Card>
            <CardHeader><CardTitle>Ảnh sản phẩm (nhiều góc)</CardTitle><CardDescription>Ảnh mặt trước rõ nét, nền đơn giản cho kết quả Try-On tốt nhất.</CardDescription></CardHeader>
            <CardContent className="space-y-4">
              {p.warnings?.map((w) => <Alert key={w} variant="warning">{w}</Alert>)}
              <Field label="Loại ảnh"><Select value={role} onChange={(e) => setRole(e.target.value)} className="w-56">{Object.entries(cats.roles).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
              <ImageDrop busy={up.busy} onFiles={(files) => up.run(async () => {
                for (const file of files) { const fd = new FormData(); fd.append("file", file); fd.append("role", role); await api.form(`/api/products/${id}/images`, fd); }
                reload();
              })} />
              <ErrorBox error={up.error} />
              <RefGallery images={p.images ?? []} roles={cats.roles} onChange={reload} />
            </CardContent>
          </Card>
          <Card><CardHeader><CardTitle>Master Reference Frames</CardTitle></CardHeader><CardContent><MasterFrameGrid frames={p.master_frames ?? []} onChange={reload} /></CardContent></Card>
        </div>
        <Card className="lg:col-span-2"><CardHeader><CardTitle>Thông tin & Reference Profile</CardTitle></CardHeader><CardContent><ProductForm initial={p} cats={cats} onSaved={() => reload()} /></CardContent></Card>
      </div>
    </div>
  );
}

function ProductList({ cats }: { cats: Cats }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const { data, error } = useApi<Product[]>(`/api/products?q=${encodeURIComponent(q)}&category=${cat}`);
  const [creating, setCreating] = useState(false);
  return (
    <div>
      <PageHeader title="Product Library" description="Quản lý sản phẩm thời trang, ảnh nhiều góc và Product Reference Profile."
        actions={<Button onClick={() => setCreating(true)}><Plus />Thêm sản phẩm</Button>} />
      {creating && <Card className="mb-6"><CardHeader><CardTitle>Sản phẩm mới</CardTitle></CardHeader><CardContent><ProductForm cats={cats} onSaved={(p) => router.push(`/products/?id=${p.id}`)} /></CardContent></Card>}
      <div className="mb-4 flex flex-wrap gap-3">
        <Input className="max-w-sm" placeholder="Tìm sản phẩm..." value={q} onChange={(e) => setQ(e.target.value)} />
        <Select className="w-56" value={cat} onChange={(e) => setCat(e.target.value)}><option value="">Tất cả danh mục</option>{Object.entries(cats.categories).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
      </div>
      <ErrorBox error={error} />
      {!data && !error && <Loading />}
      {data?.length === 0 && <EmptyState icon={Shirt} title="Chưa có sản phẩm">Bấm “Thêm sản phẩm”, sau đó tải ảnh sản phẩm.</EmptyState>}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {data?.map((p) => (
          <Link key={p.id} href={`/products/?id=${p.id}`} className="block">
            <Thumb url={p.cover_url} />
            <div className="mt-2 truncate text-sm font-medium">{p.name}</div>
            <div className="text-xs text-slate-500">{p.category_label} · {p.image_count} ảnh</div>
          </Link>
        ))}
      </div>
    </div>
  );
}

function Inner() {
  const id = useSearchParams().get("id");
  const { data: cats, error } = useApi<Cats>("/api/products/categories");
  if (error) return <ErrorBox error={error} />;
  if (!cats) return <Loading />;
  return id ? <ProductDetail id={Number(id)} cats={cats} /> : <ProductList cats={cats} />;
}

export default function ProductsPage() {
  return <Suspense fallback={<Loading />}><Inner /></Suspense>;
}
