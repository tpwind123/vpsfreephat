"use client";

import { Clapperboard, Film, HardDrive, Loader, Shirt, Sparkles, UserRound, Wand2 } from "lucide-react";
import Link from "next/link";
import { EngineBadge, ErrorBox, Loading, PageHeader, StatCard, StatusBadge } from "@/components/common";
import { JobCard } from "@/components/job-card";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { fileUrl, formatBytes, formatDate } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { EngineStatus, Job, Video } from "@/lib/types";

type Dashboard = {
  counts: Record<string, number>;
  storage: { data_dir: string; used_bytes: number; disk: { free_gb: number | null; total_gb: number | null } };
  recent_videos: Video[];
  active_jobs: Job[];
  engines: Record<string, EngineStatus>;
  hardware: { tier: string; label: string } | null;
};
type Live = {
  ram: { total_gb: number; available_gb: number; used_percent: number };
  cpu_percent: number | null;
  gpus: { name: string; vram_total_gb: number; vram_used_gb: number; utilization_percent: number | null }[];
};

const ENGINE_LABELS: Record<string, string> = {
  comfyui: "ComfyUI (AI Engine)",
  ffmpeg: "FFmpeg",
  tryon: "Virtual Try-On",
  photo_motion: "Photo Motion Video",
  face_lock: "Face Identity Lock",
  quality_control: "Quality Control",
};

export default function DashboardPage() {
  const { data, error, reload } = useApi<Dashboard>("/api/dashboard", 4000);
  const { data: live } = useApi<Live>("/api/system/live", 3000);

  return (
    <div>
      <PageHeader
        title="Dashboard"
        description="Tổng quan studio: video, sản phẩm, người mẫu, tình trạng AI engine và tài nguyên máy."
        actions={
          <Link href="/create/">
            <Button size="xl" className="bg-gradient-to-r from-indigo-600 to-fuchsia-600 hover:from-indigo-700 hover:to-fuchsia-700">
              <Sparkles /> CREATE AFFILIATE VIDEO
            </Button>
          </Link>
        }
      />
      <ErrorBox error={error} />
      {!data && !error && <Loading />}
      {data && (
        <div className="space-y-6">
          {!data.hardware && (
            <Alert variant="warning" title="Chưa kiểm tra cấu hình máy">
              Hãy vào <Link className="underline" href="/hardware/">Hardware Check</Link> để biết máy bạn chạy được model AI nào trước khi tải model.
            </Alert>
          )}
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <StatCard icon={Film} label="Tổng số video" value={data.counts.videos_total} />
            <StatCard icon={Clapperboard} label="Video hoàn thành" value={data.counts.videos_completed} hint={`${data.counts.videos_failed} lỗi`} />
            <StatCard icon={Loader} label="Video đang xử lý" value={data.counts.videos_processing} />
            <StatCard icon={Wand2} label="Ảnh Try-On / Master Frame" value={`${data.counts.tryon_images} / ${data.counts.master_frames}`} />
            <StatCard icon={Shirt} label="Sản phẩm" value={data.counts.products} />
            <StatCard icon={UserRound} label="Người mẫu" value={data.counts.talents} />
            <StatCard
              icon={HardDrive}
              label="Dung lượng dữ liệu"
              value={formatBytes(data.storage.used_bytes)}
              hint={data.storage.disk.free_gb != null ? `Ổ đĩa còn trống ${data.storage.disk.free_gb} GB` : undefined}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader><CardTitle>Tình trạng AI engine</CardTitle></CardHeader>
              <CardContent className="grid gap-2 sm:grid-cols-2">
                {Object.entries(ENGINE_LABELS).map(([k, label]) => {
                  const e = data.engines[k];
                  if (!e) return null;
                  return (
                    <div key={k} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2">
                      <span className="text-sm text-slate-700">{label}</span>
                      <EngineBadge ok={Boolean(e.ok ?? e.online)} label={e.label} />
                    </div>
                  );
                })}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Tài nguyên máy</CardTitle></CardHeader>
              <CardContent className="space-y-3 text-sm">
                {live ? (
                  <>
                    <div>
                      <div className="mb-1 flex justify-between"><span>RAM</span><span>{live.ram.used_percent}% / {live.ram.total_gb} GB</span></div>
                      <Progress value={live.ram.used_percent} />
                    </div>
                    {live.cpu_percent != null && (
                      <div>
                        <div className="mb-1 flex justify-between"><span>CPU</span><span>{live.cpu_percent}%</span></div>
                        <Progress value={live.cpu_percent} />
                      </div>
                    )}
                    {live.gpus.length === 0 && <div className="text-slate-500">Không phát hiện GPU NVIDIA</div>}
                    {live.gpus.map((g) => (
                      <div key={g.name}>
                        <div className="mb-1 flex justify-between"><span className="truncate">{g.name}</span><span>{g.vram_used_gb}/{g.vram_total_gb} GB</span></div>
                        <Progress value={(100 * g.vram_used_gb) / (g.vram_total_gb || 1)} />
                      </div>
                    ))}
                  </>
                ) : <Loading />}
                {data.hardware && <div className="rounded bg-slate-50 p-2 text-xs text-slate-600">{data.hardware.label}</div>}
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader className="flex-row items-center justify-between">
                <CardTitle>Lịch sử tạo video</CardTitle>
                <Link href="/videos/" className="text-sm text-indigo-600 hover:underline">Xem tất cả</Link>
              </CardHeader>
              <CardContent>
                {data.recent_videos.length === 0 ? (
                  <p className="text-sm text-slate-500">Chưa có video nào. Bấm “CREATE AFFILIATE VIDEO” để bắt đầu.</p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {data.recent_videos.map((v) => (
                      <Link key={v.id} href={`/videos/?id=${v.id}`} className="flex items-center gap-3 py-2 hover:bg-slate-50">
                        <div className="h-14 w-10 shrink-0 overflow-hidden rounded bg-slate-200">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          {v.thumbnail_url && <img src={fileUrl(v.thumbnail_url)} alt="" className="h-full w-full object-cover" />}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-sm font-medium">{v.title}</div>
                          <div className="text-xs text-slate-500">{v.kind_label} · {formatDate(v.created_at)}</div>
                        </div>
                        <StatusBadge status={v.status} />
                      </Link>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Tác vụ đang chạy</CardTitle></CardHeader>
              <CardContent className="space-y-2">
                {data.active_jobs.length === 0 ? (
                  <p className="text-sm text-slate-500">Không có tác vụ nào.</p>
                ) : data.active_jobs.map((j) => <JobCard key={j.id} job={j} onChange={reload} compact />)}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
