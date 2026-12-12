"use client";

import { Check } from "lucide-react";
import { useState } from "react";
import { PageHeader } from "@/components/common";
import { TryOnPanel } from "@/components/tryon-panel";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { VideoBuilder } from "@/components/video-builder";
import type { MasterFrame } from "@/lib/types";
import { cn } from "@/lib/utils";

const STEPS = ["Người mẫu & sản phẩm + Try-On", "Master Reference Frame", "Dựng video & xuất MP4"];

export default function CreatePage() {
  const [master, setMaster] = useState<MasterFrame | null>(null);
  const [step, setStep] = useState(0);
  return (
    <div>
      <PageHeader title="One Click Affiliate Video" description="Quy trình đầy đủ: chọn người mẫu và sản phẩm → AI Try-On (hoặc ảnh tải lên) → chọn Master Reference Frame → dựng video → xuất MP4." />
      <div className="mb-6 flex flex-wrap gap-2">
        {STEPS.map((s, i) => (
          <div key={s} className={cn("flex items-center gap-2 rounded-full px-4 py-2 text-sm", i === step ? "bg-indigo-600 text-white" : i < step ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-500")}>
            {i < step ? <Check className="size-4" /> : <span className="font-semibold">{i + 1}</span>} {s}
          </div>
        ))}
      </div>
      <Alert variant="info" className="mb-6">
        Đang dùng <b>Manual Mode</b>: bạn tự chọn ảnh đẹp nhất. <b>Auto Mode</b> (tự chọn ảnh dựa trên điểm chất lượng khuôn mặt/trang phục) cần hệ thống Quality Control của Phase 2 nên chưa được bật – ứng dụng không tự chấm điểm giả.
      </Alert>
      {step < 2 && (
        <>
          <TryOnPanel onMasterFrame={(m) => { setMaster(m); setStep(1); }} />
          {master && (
            <div className="mt-6 flex items-center gap-3">
              <Alert variant="success" className="flex-1">Đã chọn Master Frame #{master.id} ({master.source_label}).</Alert>
              <Button size="lg" onClick={() => setStep(2)}>Tiếp tục: dựng video →</Button>
            </div>
          )}
        </>
      )}
      {step === 2 && master && (
        <>
          <Button variant="outline" className="mb-4" onClick={() => setStep(1)}>← Quay lại Try-On</Button>
          <VideoBuilder talentId={master.talent_id} productId={master.product_id} preselect={master} />
        </>
      )}
    </div>
  );
}
