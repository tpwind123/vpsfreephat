"use client";

import { Clock, Film, HardDrive, RotateCcw } from "lucide-react";
import { ErrorBox, Loading, PageHeader, StatCard } from "@/components/common";
import { Alert } from "@/components/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatBytes, formatDate } from "@/lib/api";
import { useApi } from "@/lib/hooks";

type A = {
  videos: { by_status: Record<string, number>; by_kind: Record<string, number>; completed: number; avg_render_seconds: number | null; total_size_bytes: number; total_duration_s: number };
  jobs: { type: string; status: string; count: number }[];
  retries: number;
  tryon_by_engine: Record<string, number>;
  recent_events: { event: string; details: Record<string, unknown>; at: string }[];
  note: string;
};

export default function AnalyticsPage() {
  const { data, error } = useApi<A>("/api/analytics", 10000);
  return (
    <div>
      <PageHeader title="Video Analytics" description="Thống kê hiệu suất xử lý trên máy." />
      <ErrorBox error={error} />
      {!data && !error && <Loading />}
      {data && (
        <div className="space-y-6">
          <Alert variant="info">{data.note}</Alert>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <StatCard icon={Film} label="Video thành công" value={data.videos.completed} hint={`${data.videos.by_status.failed ?? 0} thất bại`} />
            <StatCard icon={Clock} label="Thời gian dựng trung bình" value={data.videos.avg_render_seconds != null ? `${data.videos.avg_render_seconds}s` : "-"} />
            <StatCard icon={HardDrive} label="Dung lượng video" value={formatBytes(data.videos.total_size_bytes)} hint={`${data.videos.total_duration_s}s nội dung`} />
            <StatCard icon={RotateCcw} label="Số lần chạy lại" value={data.retries} />
          </div>
          <div className="grid gap-6 md:grid-cols-2">
            <Card><CardHeader><CardTitle>Theo loại video</CardTitle></CardHeader><CardContent className="space-y-1 text-sm">
              {Object.entries(data.videos.by_kind).map(([k, n]) => <div key={k} className="flex justify-between"><span>{k === "photo_motion" ? "Photo Motion" : "AI Generated"}</span><b>{n}</b></div>)}
              {Object.keys(data.videos.by_kind).length === 0 && <p className="text-slate-500">Chưa có dữ liệu.</p>}
              <div className="pt-2 font-medium">Ảnh Try-On theo engine</div>
              {Object.entries(data.tryon_by_engine).map(([k, n]) => <div key={k} className="flex justify-between"><span>{k}</span><b>{n}</b></div>)}
            </CardContent></Card>
            <Card><CardHeader><CardTitle>Tác vụ theo loại / trạng thái</CardTitle></CardHeader><CardContent className="space-y-1 text-sm">
              {data.jobs.map((j) => <div key={`${j.type}-${j.status}`} className="flex justify-between"><span>{j.type} · {j.status}</span><b>{j.count}</b></div>)}
              {data.jobs.length === 0 && <p className="text-slate-500">Chưa có dữ liệu.</p>}
            </CardContent></Card>
          </div>
          <Card><CardHeader><CardTitle>Nhật ký gần đây</CardTitle></CardHeader><CardContent className="space-y-1 text-xs text-slate-600">
            {data.recent_events.map((e, i) => <div key={i} className="flex justify-between gap-2"><span>{e.event} {String(e.details.type ?? "")}</span><span>{formatDate(e.at)}</span></div>)}
          </CardContent></Card>
        </div>
      )}
    </div>
  );
}
