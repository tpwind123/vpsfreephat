"use client";

import { CheckCircle2, Circle } from "lucide-react";
import Link from "next/link";
import { PageHeader } from "@/components/common";
import { Alert } from "@/components/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useApi } from "@/lib/hooks";
import type { EngineStatus } from "@/lib/types";

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader className="flex-row items-center gap-3">
        <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-sm font-bold text-white">{n}</div>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 pl-16 text-sm leading-relaxed text-slate-700 [&_code]:rounded [&_code]:bg-slate-100 [&_code]:px-1 [&_code]:font-mono [&_code]:text-[13px] [&_li]:ml-4 [&_li]:list-decimal [&_ul>li]:list-disc">
        {children}
      </CardContent>
    </Card>
  );
}

function Check({ ok, label }: { ok: boolean; label: string }) {
  return <div className="flex items-center gap-2 text-sm">{ok ? <CheckCircle2 className="size-4 text-emerald-600" /> : <Circle className="size-4 text-slate-300" />}{label}</div>;
}

export default function GuidePage() {
  const { data } = useApi<{ engines: Record<string, EngineStatus> }>("/api/system/status");
  const { data: hw } = useApi<{ report: unknown }>("/api/hardware");
  const e = data?.engines;
  return (
    <div>
      <PageHeader title="Hướng dẫn cài đặt & sử dụng" description="Dành cho người không biết lập trình. Làm lần lượt từng bước." />
      <Card className="mb-6">
        <CardHeader><CardTitle>Tình trạng máy của bạn</CardTitle></CardHeader>
        <CardContent className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <Check ok={true} label="Ứng dụng (backend) đang chạy" />
          <Check ok={Boolean(hw?.report)} label="Đã kiểm tra cấu hình máy" />
          <Check ok={Boolean(e?.ffmpeg?.ok)} label="FFmpeg đã cài" />
          <Check ok={Boolean(e?.comfyui?.online)} label="ComfyUI đang chạy" />
          <Check ok={Boolean(e?.tryon?.ok)} label="Có engine Virtual Try-On sẵn sàng" />
        </CardContent>
      </Card>
      <div className="space-y-4">
        <Step n={1} title="Cài phần mềm nền (một lần)">
          <ol>
            <li><b>Python 3.12</b>: tải tại <code>python.org/downloads</code> → chạy file cài → <b>tích ô “Add python.exe to PATH”</b> → Install Now.</li>
            <li><b>Node.js LTS</b> (bản 22 hoặc mới hơn): tải tại <code>nodejs.org</code> → cài mặc định (Next → Next → Install).</li>
            <li><b>FFmpeg</b>: <code>setup.bat</code> sẽ hỏi bạn có muốn cài bằng <code>winget</code> không (nếu máy có winget). Nếu không, tải bản “release essentials” tại <code>gyan.dev/ffmpeg/builds</code>, giải nén và chép thư mục <code>bin</code> vào <code>tools\ffmpeg\bin</code> trong thư mục ứng dụng.</li>
          </ol>
        </Step>
        <Step n={2} title="Cài ứng dụng">
          <ol>
            <li>Giải nén thư mục ứng dụng vào ổ có nhiều dung lượng, ví dụ <code>D:\AI\AffiliateStudio</code> (tránh đường dẫn có dấu tiếng Việt).</li>
            <li>Nhấp đúp <code>setup.bat</code>. Script tạo môi trường Python riêng, cài thư viện, build giao diện. Mất 3–10 phút, cần Internet.</li>
            <li>Nhấp đúp <code>check_hardware.bat</code> để xem máy có GPU NVIDIA và bao nhiêu VRAM.</li>
          </ol>
        </Step>
        <Step n={3} title="Mở ứng dụng">
          <ol>
            <li>Nhấp đúp <code>START.bat</code>. Trình duyệt tự mở <code>http://127.0.0.1:8000</code>. Giữ cửa sổ đen mở trong lúc dùng.</li>
            <li>Tắt ứng dụng: đóng cửa sổ đó hoặc chạy <code>stop.bat</code>.</li>
            <li>Vào <Link className="text-indigo-600 underline" href="/hardware/">Hardware Check</Link> → bấm “Kiểm tra cấu hình ngay”.</li>
          </ol>
          <Alert variant="info">Không có GPU NVIDIA? Bạn vẫn dùng được: quản lý người mẫu/sản phẩm, tải ảnh người mẫu đã mặc sản phẩm và tạo <b>Photo Motion Video</b> 9:16 có chữ, logo, nhạc. Bỏ qua bước 4–5.</Alert>
        </Step>
        <Step n={4} title="Cài ComfyUI (khi có GPU NVIDIA ≥ 8 GB VRAM)">
          <ol>
            <li>Vào <code>github.com/comfyanonymous/ComfyUI/releases</code>, tải file <code>ComfyUI_windows_portable_nvidia.7z</code> (khoảng 2 GB).</li>
            <li>Cài <b>7-Zip</b> (<code>7-zip.org</code>), chuột phải file .7z → 7-Zip → Extract Here, ví dụ vào <code>D:\AI\ComfyUI_windows_portable</code>.</li>
            <li>Nhấp đúp <code>run_nvidia_gpu.bat</code> trong thư mục đó. Đợi tới khi thấy dòng <code>To see the GUI go to: http://127.0.0.1:8188</code>.</li>
            <li>Trong ứng dụng → <Link className="text-indigo-600 underline" href="/settings/">Settings</Link>: điền thư mục ComfyUI là <code>D:\AI\ComfyUI_windows_portable\ComfyUI</code> → Lưu → bấm “Chạy thử workflow kiểm tra kết nối”. Thấy “Thành công” là xong.</li>
          </ol>
        </Step>
        <Step n={5} title="Tải model AI (chỉ khi bạn đồng ý)">
          <ul>
            <li><b>Video AI – Wan 2.2 TI2V 5B</b> (Apache-2.0, ~17 GB): <Link className="text-indigo-600 underline" href="/model-manager/">Model Manager</Link> → “Xem dung lượng & tải” → “Tôi đồng ý tải”. File được lưu vào <code>ComfyUI\models\diffusion_models</code>, <code>text_encoders</code>, <code>vae</code>. Sau đó khởi động lại ComfyUI và bấm “Kiểm tra model”.</li>
            <li><b>Virtual Try-On – FASHN VTON v1.5</b> (~7.5 GB gồm PyTorch): đọc kỹ phần giấy phép trong Model Manager (bộ human parser đi kèm chỉ cho phép phi thương mại), xác nhận, rồi nhấp đúp <code>engines\install_fashn_vton.bat</code>. Xong bấm “Kiểm tra model”.</li>
            <li>Model khác (CatVTON, IDM-VTON...) có giấy phép phi thương mại nên bị chặn khi bật “Mục đích thương mại”.</li>
          </ul>
        </Step>
        <Step n={6} title="Tạo video đầu tiên">
          <ol>
            <li><Link className="text-indigo-600 underline" href="/talents/">Model Studio</Link> → Thêm người mẫu → tải ảnh toàn thân (chính diện, rõ mặt) + ảnh khuôn mặt → tích xác nhận quyền sử dụng hình ảnh.</li>
            <li><Link className="text-indigo-600 underline" href="/products/">Product Library</Link> → Thêm sản phẩm → tải ảnh mặt trước (nền đơn giản), thêm mặt sau nếu có.</li>
            <li><Link className="text-indigo-600 underline" href="/create/">Tạo video</Link> → chọn người mẫu + sản phẩm → “Tạo ảnh Try-On” (hoặc tải lên ảnh đã mặc sẵn) → bấm “Master” trên ảnh đẹp nhất.</li>
            <li>Bấm “Tiếp tục: dựng video” → chỉnh chữ từng cảnh, nhạc, thời lượng → “Dựng Photo Motion Video” → “Tải MP4”.</li>
          </ol>
        </Step>
        <Step n={7} title="Khắc phục lỗi thường gặp">
          <ul>
            <li><b>“Không kết nối được backend”</b>: START.bat chưa chạy hoặc đã bị đóng. Mở lại START.bat.</li>
            <li><b>“Chưa tìm thấy FFmpeg”</b>: làm lại bước 1.3 hoặc khai báo đường dẫn <code>ffmpeg.exe</code> trong Settings.</li>
            <li><b>ComfyUI “KHÔNG KẾT NỐI”</b>: chưa mở <code>run_nvidia_gpu.bat</code>, hoặc địa chỉ trong Settings khác <code>http://127.0.0.1:8188</code>.</li>
            <li><b>“CUDA out of memory”</b>: đóng game/ứng dụng dùng GPU, giảm số phiên bản Try-On, chọn chất lượng Nháp hoặc chế độ ECONOMY.</li>
            <li><b>Workflow báo thiếu node</b>: mở ComfyUI Manager, cài custom node còn thiếu, khởi động lại ComfyUI.</li>
            <li>Nhật ký chi tiết: <code>data\logs\backend.log</code>. Xem thêm file <code>docs\TROUBLESHOOTING.md</code>.</li>
          </ul>
        </Step>
      </div>
    </div>
  );
}
