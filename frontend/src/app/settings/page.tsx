"use client";

import { DatabaseBackup, Save, Wifi } from "lucide-react";
import { useEffect, useState } from "react";
import { ErrorBox, Loading, PageHeader } from "@/components/common";
import { JobCard } from "@/components/job-card";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { api, formatBytes, formatDate } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { Job } from "@/lib/types";

type SettingsResp = { values: Record<string, unknown>; readonly: { data_dir: string; host: string; port: number } };

const MODES = [
  { v: "economy", t: "ECONOMY", d: "Tiết kiệm tài nguyên: ít bước AI hơn, độ phân giải thấp hơn khi cần." },
  { v: "balanced", t: "BALANCED", d: "Cân bằng chất lượng và tốc độ (mặc định)." },
  { v: "ultra_consistency", t: "ULTRA CONSISTENCY", d: "Ưu tiên đồng nhất: nhiều bước AI hơn, chậm hơn. Không bảo đảm chính xác tuyệt đối." },
];

export default function SettingsPage() {
  const { data, error } = useApi<SettingsResp>("/api/settings");
  const [v, setV] = useState<Record<string, unknown>>({});
  const save = useAction();
  const test = useAction();
  const [saved, setSaved] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const { data: backups, reload: reloadBackups } = useApi<{ name: string; size_bytes: number; created_at: string }[]>("/api/system/backups");
  const { data: comfy, reload: reloadComfy } = useApi<{ online: boolean; version?: string; error?: string; devices?: { name: string }[] }>("/api/comfyui/status");

  useEffect(() => { if (data) setV(data.values); }, [data]);
  useEffect(() => {
    if (!job || ["completed", "failed", "cancelled"].includes(job.status)) return;
    const t = setInterval(async () => setJob(await api.get<Job>(`/api/jobs/${job.id}`)), 1000);
    return () => clearInterval(t);
  }, [job]);

  const set = (k: string, val: unknown) => { setV((o) => ({ ...o, [k]: val })); setSaved(false); };
  const s = (k: string) => String(v[k] ?? "");

  if (!data) return <div><PageHeader title="Settings" /><ErrorBox error={error} />{!error && <Loading />}</div>;

  return (
    <div>
      <PageHeader title="Settings" description="Cấu hình AI engine, hiệu năng, video mặc định và dữ liệu."
        actions={<Button onClick={() => save.run(async () => { const r = await api.put<{ values: Record<string, unknown> }>("/api/settings", v); setV(r.values); setSaved(true); reloadComfy(); })} disabled={save.busy}><Save />Lưu cài đặt</Button>} />
      <div className="space-y-4">
        <ErrorBox error={save.error} />
        {saved && <Alert variant="success">Đã lưu.</Alert>}
        <Card>
          <CardHeader><CardTitle>Chế độ xử lý</CardTitle></CardHeader>
          <CardContent className="grid gap-3 md:grid-cols-3">
            {MODES.map((m) => (
              <button key={m.v} onClick={() => set("performance_mode", m.v)}
                className={`rounded-xl border p-4 text-left ${v.performance_mode === m.v ? "border-indigo-600 bg-indigo-50 ring-2 ring-indigo-500" : "border-slate-200 hover:border-slate-400"}`}>
                <div className="font-semibold">{m.t}</div><div className="mt-1 text-xs text-slate-600">{m.d}</div>
              </button>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>ComfyUI (AI Workflow Engine)</CardTitle>
            <CardDescription>
              Trạng thái: {comfy ? (comfy.online ? <span className="text-emerald-700">đang chạy – phiên bản {comfy.version}, thiết bị {comfy.devices?.map((d) => d.name).join(", ")}</span> : <span className="text-amber-700">không kết nối</span>) : "..."}
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-2">
            <Field label="Địa chỉ ComfyUI" hint="Mặc định http://127.0.0.1:8188"><Input value={s("comfyui_url")} onChange={(e) => set("comfyui_url", e.target.value)} /></Field>
            <Field label="Thư mục ComfyUI" hint="Thư mục chứa 'models', ví dụ D:\ComfyUI_windows_portable\ComfyUI. Dùng để kiểm tra/tải model."><Input value={s("comfyui_path")} onChange={(e) => set("comfyui_path", e.target.value)} /></Field>
            <div className="md:col-span-2 flex flex-wrap items-center gap-2">
              <Button variant="outline" disabled={test.busy} onClick={() => test.run(async () => setJob(await api.post<Job>("/api/comfyui/connection-test")))}><Wifi />Chạy thử workflow kiểm tra kết nối</Button>
              <span className="text-xs text-slate-500">Lưu cài đặt trước khi kiểm tra. Workflow này không dùng AI, chỉ xác nhận gửi/nhận ảnh với ComfyUI.</span>
            </div>
            <div className="md:col-span-2"><ErrorBox error={test.error} />{job && <JobCard job={job} />}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Công cụ & engine</CardTitle></CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-2">
            <Field label="Đường dẫn ffmpeg.exe" hint="Để trống: tự tìm trong tools\ffmpeg\bin hoặc PATH"><Input value={s("ffmpeg_path")} onChange={(e) => set("ffmpeg_path", e.target.value)} /></Field>
            <Field label="Thư mục engine FASHN VTON" hint="Để trống: engines\fashn_vton"><Input value={s("fashn_vton_dir")} onChange={(e) => set("fashn_vton_dir", e.target.value)} /></Field>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Hiệu năng & GPU</CardTitle></CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-3">
            <Field label="Tác vụ GPU đồng thời" hint="Khuyến nghị 1 để tránh hết VRAM"><Input type="number" min={1} max={4} value={s("max_gpu_jobs")} onChange={(e) => set("max_gpu_jobs", Number(e.target.value))} /></Field>
            <Field label="Tác vụ CPU (FFmpeg) đồng thời"><Input type="number" min={1} max={8} value={s("max_cpu_jobs")} onChange={(e) => set("max_cpu_jobs", Number(e.target.value))} /></Field>
            <Field label="Số phiên bản Try-On mỗi lần"><Input type="number" min={1} max={4} value={s("tryon_variants")} onChange={(e) => set("tryon_variants", Number(e.target.value))} /></Field>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={Boolean(v.memory_saver)} onChange={(e) => set("memory_saver", e.target.checked)} /> Tiết kiệm bộ nhớ (giải phóng VRAM sau mỗi tác vụ)</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={Boolean(v.commercial_use)} onChange={(e) => set("commercial_use", e.target.checked)} /> Mục đích thương mại (chặn model phi thương mại)</label>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Video mặc định</CardTitle></CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-3">
            <Field label="Tỉ lệ khung hình"><Select value={s("default_aspect_ratio")} onChange={(e) => set("default_aspect_ratio", e.target.value)}><option>9:16</option><option>1:1</option><option>16:9</option></Select></Field>
            <Field label="Chất lượng"><Select value={s("default_quality")} onChange={(e) => set("default_quality", e.target.value)}><option value="draft">Nháp</option><option value="standard">Tiêu chuẩn</option><option value="high">Cao</option></Select></Field>
            <Field label="FPS Photo Motion"><Input type="number" min={15} max={60} value={s("default_fps")} onChange={(e) => set("default_fps", Number(e.target.value))} /></Field>
            <Field label="Ngôn ngữ"><Select value={s("language")} onChange={(e) => set("language", e.target.value)}><option value="vi">Tiếng Việt</option><option value="en">English (chưa dịch đầy đủ)</option></Select></Field>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Dữ liệu & sao lưu</CardTitle>
            <CardDescription>Thư mục dữ liệu: <code>{data.readonly.data_dir}</code> (đổi bằng biến AAVS_DATA_DIR trong file .env). Ảnh và video chỉ lưu trên máy bạn.</CardDescription>
          </CardHeader>
          <CardContent>
            <Button variant="outline" onClick={async () => { await api.post("/api/system/backup"); reloadBackups(); }}><DatabaseBackup />Sao lưu database ngay</Button>
            <div className="mt-3 space-y-1 text-sm">
              {backups?.slice(0, 8).map((b) => <div key={b.name} className="flex justify-between text-slate-600"><span>{b.name}</span><span>{formatBytes(b.size_bytes)} · {formatDate(b.created_at)}</span></div>)}
              {backups?.length === 0 && <div className="text-slate-500">Chưa có bản sao lưu.</div>}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
