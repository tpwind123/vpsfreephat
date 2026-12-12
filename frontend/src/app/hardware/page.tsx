"use client";

import { Cpu, RefreshCw } from "lucide-react";
import { ErrorBox, Loading, PageHeader } from "@/components/common";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, formatDate } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";

type Report = {
  os: { system: string; release: string; version: string; machine: string; python: string };
  cpu: { name: string | null; physical: number | null; logical: number | null };
  ram: { total_gb: number | null; available_gb: number | null };
  nvidia: { available: boolean; reason?: string; cuda_driver_version?: string | null;
    gpus?: { name: string; vram_total_gb: number | null; driver_version: string }[] };
  other_gpus: { name: string; vendor: string; vram_total_gb: number | null }[];
  disk: { path: string; free_gb: number | null; total_gb: number | null };
  assessment: { tier: string; label: string; can_ai_tryon: boolean; can_ai_video: boolean; notes: string[] };
  scanned_at: string;
};
type ModelFit = {
  key: string; name: string; task: string; phase: number; download_size_gb: number; commercial_use: string;
  requirements: { min_vram_gb: number; recommended_vram_gb: number; min_ram_gb: number; vram_note?: string };
  compatibility: { status: string; reasons: string[] };
};

const COMPAT: Record<string, { label: string; v: "success" | "warning" | "danger" | "muted" }> = {
  compatible: { label: "Phù hợp", v: "success" },
  limited: { label: "Chạy được (hạn chế)", v: "warning" },
  incompatible: { label: "Không phù hợp", v: "danger" },
  unknown: { label: "Chưa rõ", v: "muted" },
};
const TASKS: Record<string, string> = {
  virtual_tryon: "Virtual Try-On", image_to_video: "Video AI", face_recognition: "Nhận diện khuôn mặt", tts: "Giọng đọc",
};

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-slate-100 py-1.5 text-sm last:border-0">
      <span className="text-slate-500">{k}</span>
      <span className="text-right font-medium text-slate-800">{v ?? "không xác định"}</span>
    </div>
  );
}

export default function HardwarePage() {
  const { data, error, setData } = useApi<{ report: Report | null; models: ModelFit[] }>("/api/hardware");
  const scan = useAction();
  const r = data?.report;

  return (
    <div>
      <PageHeader
        title="Hardware Check"
        description="Kiểm tra cấu hình máy để biết model AI nào chạy được. Ứng dụng không tự tải model lớn khi chưa kiểm tra và chưa có sự đồng ý của bạn."
        actions={
          <Button onClick={() => scan.run(async () => setData(await api.post("/api/hardware/scan")))} disabled={scan.busy}>
            <RefreshCw className={scan.busy ? "animate-spin" : ""} /> {r ? "Kiểm tra lại" : "Kiểm tra cấu hình ngay"}
          </Button>
        }
      />
      <ErrorBox error={error || scan.error} />
      {!data && !error && <Loading />}
      {data && !r && (
        <Card><CardContent className="flex flex-col items-center py-12 text-center">
          <Cpu className="mb-3 size-12 text-indigo-500" />
          <p className="max-w-lg text-sm text-slate-600">Chưa có kết quả. Bấm “Kiểm tra cấu hình ngay” (mất vài giây). Bạn cũng có thể chạy file <b>check_hardware.bat</b> trong thư mục ứng dụng.</p>
        </CardContent></Card>
      )}
      {r && (
        <div className="space-y-6">
          <Alert variant={r.assessment.can_ai_tryon ? "success" : "warning"} title={r.assessment.label}>
            Kiểm tra lúc {formatDate(r.scanned_at)}.
            {!r.assessment.can_ai_tryon && " Bạn vẫn dùng được: quản lý người mẫu/sản phẩm, tải lên ảnh người mẫu đã mặc sản phẩm, và tạo Photo Motion Video bằng FFmpeg."}
          </Alert>
          {r.assessment.notes.map((n) => <Alert key={n} variant="info">{n}</Alert>)}
          <div className="grid gap-6 md:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>Hệ thống</CardTitle></CardHeader>
              <CardContent>
                <Row k="Hệ điều hành" v={`${r.os.system} ${r.os.release} (${r.os.machine})`} />
                <Row k="CPU" v={r.cpu.name} />
                <Row k="Số nhân" v={r.cpu.physical ? `${r.cpu.physical} nhân / ${r.cpu.logical} luồng` : `${r.cpu.logical} luồng`} />
                <Row k="RAM" v={r.ram.total_gb != null ? `${r.ram.total_gb} GB (trống ${r.ram.available_gb} GB)` : null} />
                <Row k="Ổ đĩa dữ liệu" v={r.disk.free_gb != null ? `Trống ${r.disk.free_gb} / ${r.disk.total_gb} GB` : null} />
                <Row k="Python backend" v={r.os.python} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>GPU</CardTitle></CardHeader>
              <CardContent>
                {r.nvidia.available ? (
                  <>
                    {r.nvidia.gpus?.map((g) => (
                      <div key={g.name} className="mb-2">
                        <Row k="GPU NVIDIA" v={g.name} />
                        <Row k="VRAM" v={g.vram_total_gb != null ? `${g.vram_total_gb} GB` : null} />
                        <Row k="Driver" v={g.driver_version} />
                      </div>
                    ))}
                    <Row k="CUDA (driver hỗ trợ)" v={r.nvidia.cuda_driver_version} />
                  </>
                ) : (
                  <p className="text-sm text-slate-600">{r.nvidia.reason}</p>
                )}
                {r.other_gpus.map((g) => <Row key={g.name} k={`GPU ${g.vendor}`} v={`${g.name}${g.vram_total_gb ? ` (${g.vram_total_gb} GB)` : ""}`} />)}
              </CardContent>
            </Card>
          </div>
          <Card>
            <CardHeader>
              <CardTitle>Model AI phù hợp với máy</CardTitle>
              <CardDescription>So sánh với yêu cầu công bố của từng model. Đây là hướng dẫn tham khảo, không phải cam kết.</CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-sm">
                <thead className="text-left text-xs uppercase text-slate-500">
                  <tr><th className="py-2">Model</th><th>Chức năng</th><th>VRAM tối thiểu / khuyến nghị</th><th>Dung lượng</th><th>Đánh giá</th></tr>
                </thead>
                <tbody>
                  {data.models.map((m) => (
                    <tr key={m.key} className="border-t border-slate-100 align-top">
                      <td className="py-2 font-medium">{m.name}<div className="text-xs font-normal text-slate-400">Phase {m.phase}</div></td>
                      <td>{TASKS[m.task] ?? m.task}</td>
                      <td>{m.requirements.min_vram_gb ? `${m.requirements.min_vram_gb} / ${m.requirements.recommended_vram_gb} GB` : "CPU"}</td>
                      <td>{m.download_size_gb ? `~${m.download_size_gb} GB` : "-"}</td>
                      <td>
                        <Badge variant={COMPAT[m.compatibility.status].v}>{COMPAT[m.compatibility.status].label}</Badge>
                        <div className="mt-1 text-xs text-slate-500">{m.compatibility.reasons.join(" · ")}</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
