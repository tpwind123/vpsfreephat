"use client";

import { ArrowLeft, Plus, Save, Trash2, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { EmptyState, ErrorBox, Loading, PageHeader, Thumb } from "@/components/common";
import { ImageDrop } from "@/components/image-upload";
import { MasterFrameGrid, RefGallery } from "@/components/ref-gallery";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { Talent } from "@/lib/types";

const ROLES: Record<string, string> = { face_front: "Khuôn mặt chính diện", face_side: "Khuôn mặt góc nghiêng", full_body: "Toàn thân", reference: "Ảnh tham chiếu khác" };

function TalentForm({ initial, onSaved }: { initial?: Talent; onSaved: (t: Talent) => void }) {
  const [f, setF] = useState({
    name: initial?.name ?? "", category: initial?.category ?? "nu", notes: initial?.notes ?? "",
    rights_confirmed: initial?.rights_confirmed ?? false, hair_style: initial?.identity.hair_style ?? "",
    skin_tone: initial?.identity.skin_tone ?? "", distinguishing_features: initial?.identity.distinguishing_features ?? "",
  });
  const act = useAction();
  return (
    <div className="space-y-3">
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Tên người mẫu"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="VD: Linh – mẫu nữ 1" /></Field>
        <Field label="Phân loại"><Select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}><option value="nu">Nữ</option><option value="nam">Nam</option><option value="khac">Khác</option></Select></Field>
        <Field label="Kiểu tóc"><Input value={f.hair_style} onChange={(e) => setF({ ...f, hair_style: e.target.value })} placeholder="VD: tóc đen dài, mái thưa" /></Field>
        <Field label="Màu da"><Input value={f.skin_tone} onChange={(e) => setF({ ...f, skin_tone: e.target.value })} /></Field>
      </div>
      <Field label="Đặc điểm nhận diện"><Textarea value={f.distinguishing_features} onChange={(e) => setF({ ...f, distinguishing_features: e.target.value })} placeholder="VD: nốt ruồi dưới mắt trái, má lúm..." /></Field>
      <Field label="Ghi chú"><Textarea value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
      <label className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm">
        <input type="checkbox" className="mt-0.5" checked={f.rights_confirmed} onChange={(e) => setF({ ...f, rights_confirmed: e.target.checked })} />
        Tôi xác nhận có quyền sử dụng hình ảnh của người này cho mục đích quảng cáo (bắt buộc trước khi chạy Virtual Try-On).
      </label>
      <ErrorBox error={act.error} />
      <Button disabled={act.busy || !f.name.trim()} onClick={() => act.run(async () => {
        const t = initial ? await api.patch<Talent>(`/api/talents/${initial.id}`, f) : await api.post<Talent>("/api/talents", f);
        onSaved(t);
      })}><Save />{initial ? "Lưu thay đổi" : "Tạo người mẫu"}</Button>
    </div>
  );
}

function TalentDetail({ id }: { id: number }) {
  const router = useRouter();
  const { data: t, error, reload } = useApi<Talent>(`/api/talents/${id}`);
  const [role, setRole] = useState("full_body");
  const up = useAction();
  if (error) return <ErrorBox error={error} />;
  if (!t) return <Loading />;
  return (
    <div>
      <PageHeader title={t.name} description="Hồ sơ nhận diện (Identity Profile) và ảnh tham chiếu của người mẫu."
        actions={<>
          <Link href="/talents/"><Button variant="outline"><ArrowLeft />Danh sách</Button></Link>
          <Button variant="destructive" onClick={async () => { if (confirm("Xóa người mẫu và toàn bộ ảnh liên quan khỏi máy?")) { await api.del(`/api/talents/${id}`); router.push("/talents/"); } }}><Trash2 />Xóa</Button>
        </>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader><CardTitle>Ảnh tham chiếu</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap items-end gap-3">
                <Field label="Loại ảnh"><Select value={role} onChange={(e) => setRole(e.target.value)} className="w-56">{Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
              </div>
              <ImageDrop busy={up.busy} onFiles={(files) => up.run(async () => {
                for (const file of files) { const fd = new FormData(); fd.append("file", file); fd.append("role", role); await api.form(`/api/talents/${id}/images`, fd); }
                reload();
              })} />
              <ErrorBox error={up.error} />
              <RefGallery images={t.images ?? []} roles={ROLES} onChange={reload} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Master Reference Frames</CardTitle></CardHeader>
            <CardContent><MasterFrameGrid frames={t.master_frames ?? []} onChange={reload} /></CardContent>
          </Card>
        </div>
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Face Identity Profile</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-sm">
              {t.identity_checklist?.map((c) => (
                <div key={c.role} className="flex justify-between"><span>{c.label}</span><Badge variant={c.ok ? "success" : "warning"}>{c.ok ? "Đã có" : "Thiếu"}</Badge></div>
              ))}
              <div className="flex justify-between"><span>Face embedding</span><Badge variant="muted">{t.identity.has_face_embedding ? "Đã tính" : "Chưa tính"}</Badge></div>
              <Alert variant="info">{t.identity.embedding_status}. Hiện tại ứng dụng chưa đo độ giống khuôn mặt – sẽ có ở Phase 2 (dùng OpenCV SFace, giấy phép Apache-2.0).</Alert>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Thông tin</CardTitle></CardHeader>
            <CardContent><TalentForm initial={t} onSaved={() => reload()} /></CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

function TalentList() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const { data, error } = useApi<Talent[]>(`/api/talents?q=${encodeURIComponent(q)}`);
  const [creating, setCreating] = useState(false);
  return (
    <div>
      <PageHeader title="Model Studio" description="Quản lý người mẫu: ảnh khuôn mặt, ảnh toàn thân, hồ sơ nhận diện và Master Reference Frame."
        actions={<Button onClick={() => setCreating(true)}><Plus />Thêm người mẫu</Button>} />
      {creating && (
        <Card className="mb-6"><CardHeader><CardTitle>Người mẫu mới</CardTitle></CardHeader>
          <CardContent><TalentForm onSaved={(t) => router.push(`/talents/?id=${t.id}`)} /></CardContent></Card>
      )}
      <Input className="mb-4 max-w-sm" placeholder="Tìm theo tên..." value={q} onChange={(e) => setQ(e.target.value)} />
      <ErrorBox error={error} />
      {!data && !error && <Loading />}
      {data?.length === 0 && <EmptyState icon={UserRound} title="Chưa có người mẫu">Bấm “Thêm người mẫu”, sau đó tải ảnh toàn thân và ảnh khuôn mặt.</EmptyState>}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {data?.map((t) => (
          <Link key={t.id} href={`/talents/?id=${t.id}`} className="block">
            <Thumb url={t.cover_url} />
            <div className="mt-2 truncate text-sm font-medium">{t.name}</div>
            <div className="text-xs text-slate-500">{t.image_count} ảnh {t.rights_confirmed ? "" : "· chưa xác nhận quyền"}</div>
          </Link>
        ))}
      </div>
    </div>
  );
}

function Inner() {
  const sp = useSearchParams();
  const id = sp.get("id");
  useEffect(() => { window.scrollTo(0, 0); }, [id]);
  return id ? <TalentDetail id={Number(id)} /> : <TalentList />;
}

export default function TalentsPage() {
  return <Suspense fallback={<Loading />}><Inner /></Suspense>;
}
