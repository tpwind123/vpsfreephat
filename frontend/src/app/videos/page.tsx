"use client";

import { ArrowLeft, Download, Film, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { EmptyState, ErrorBox, Loading, PageHeader, StatusBadge } from "@/components/common";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { api, fileUrl, formatBytes, formatDate } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Video } from "@/lib/types";

function Detail({ id }: { id: number }) {
  const router = useRouter();
  const { data: v, error } = useApi<Video>(`/api/videos/${id}`, 3000);
  if (error) return <ErrorBox error={error} />;
  if (!v) return <Loading />;
  return (
    <div>
      <PageHeader title={v.title} description={`${v.kind_label} · ${formatDate(v.created_at)}`}
        actions={<>
          <Link href="/videos/"><Button variant="outline"><ArrowLeft />Thư viện</Button></Link>
          {v.url && <a href={fileUrl(`/api/videos/${v.id}/download`)}><Button variant="success"><Download />Tải MP4</Button></a>}
          <Button variant="destructive" onClick={async () => { if (confirm("Xóa video khỏi máy?")) { try { await api.del(`/api/videos/${id}`); router.push("/videos/"); } catch (e) { alert((e as Error).message); } } }}><Trash2 />Xóa</Button>
        </>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card><CardContent className="pt-5">
          {v.url ? <video src={fileUrl(v.url)} controls className="w-full rounded-lg bg-black" /> : <div className="flex aspect-[9/16] items-center justify-center rounded-lg bg-slate-100"><StatusBadge status={v.status} /></div>}
          <div className="mt-3 space-y-1 text-sm text-slate-600">
            <div><Badge variant={v.kind === "photo_motion" ? "info" : "default"}>{v.kind_label}</Badge></div>
            <div>Trạng thái: <StatusBadge status={v.status} /></div>
            {v.width > 0 && <div>{v.width}×{v.height} · {v.duration_s}s · {formatBytes(v.size_bytes)}</div>}
            {v.render_seconds > 0 && <div>Thời gian dựng: {v.render_seconds}s</div>}
            {v.job_id && <div><Link className="text-indigo-600 underline" href="/jobs/">Tác vụ #{v.job_id}</Link></div>}
          </div>
        </CardContent></Card>
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Các cảnh</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <Alert variant="info">Kiểm tra chất lượng tự động (khuôn mặt, trang phục, nhấp nháy...) thuộc Phase 2. Trạng thái QC hiện là “Chưa kiểm tra” – ứng dụng không tạo điểm số giả.</Alert>
            {v.scenes?.map((s) => (
              <div key={s.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 p-2">
                <div className="w-6 text-center font-semibold text-slate-500">{s.order_index + 1}</div>
                {s.url ? <video src={fileUrl(s.url)} className="h-24 rounded bg-black" muted loop onMouseEnter={(e) => e.currentTarget.play()} onMouseLeave={(e) => e.currentTarget.pause()} /> : <div className="h-24 w-14 rounded bg-slate-100" />}
                <div className="min-w-0 flex-1 text-sm">
                  <div className="font-medium">{s.motion} · {s.duration_s}s</div>
                  {s.text && <div className="truncate text-slate-500">“{s.text}”</div>}
                </div>
                <StatusBadge status={s.status} />
                <StatusBadge status={s.qc_status} />
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function List() {
  const [kind, setKind] = useState("");
  const { data, error } = useApi<Video[]>(`/api/videos${kind ? `?kind=${kind}` : ""}`, 5000);
  return (
    <div>
      <PageHeader title="Thư viện video" description="Tất cả video đã tạo, lưu trên máy của bạn." />
      <Select className="mb-4 w-64" value={kind} onChange={(e) => setKind(e.target.value)}>
        <option value="">Tất cả loại</option><option value="photo_motion">Photo Motion Video</option><option value="ai_generated">AI Generated Video</option>
      </Select>
      <ErrorBox error={error} />
      {!data && !error && <Loading />}
      {data?.length === 0 && <EmptyState icon={Film} title="Chưa có video">Vào “Tạo video” để tạo video đầu tiên.</EmptyState>}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {data?.map((v) => (
          <Link key={v.id} href={`/videos/?id=${v.id}`} className="block overflow-hidden rounded-lg border border-slate-200 bg-white hover:shadow">
            <div className="aspect-[9/16] bg-slate-100">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {v.thumbnail_url && <img src={fileUrl(v.thumbnail_url)} alt="" className="h-full w-full object-cover" />}
            </div>
            <div className="space-y-1 p-2">
              <div className="truncate text-sm font-medium">{v.title}</div>
              <div className="flex items-center justify-between"><Badge variant={v.kind === "photo_motion" ? "info" : "default"}>{v.kind === "photo_motion" ? "Photo Motion" : "AI Video"}</Badge><StatusBadge status={v.status} /></div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}

function Inner() {
  const id = useSearchParams().get("id");
  return id ? <Detail id={Number(id)} /> : <List />;
}

export default function VideosPage() {
  return <Suspense fallback={<Loading />}><Inner /></Suspense>;
}
