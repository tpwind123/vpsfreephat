"use client";

import Link from "next/link";
import { ErrorBox, Loading, PageHeader } from "@/components/common";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useApi } from "@/lib/hooks";

type Opts = { motions: Record<string, string>; ffmpeg: boolean; ai: { available: boolean; status_label: string; reason: string; motions: Record<string, string>; styles: Record<string, string> } };
const AI_VI: Record<string, string> = {
  catwalk: "Catwalk", walk: "Đi bộ", turn: "Xoay người", side_turn: "Quay nghiêng", pose: "Tạo dáng", showcase: "Giới thiệu trang phục",
  touch_fabric: "Chạm nhẹ vào vải", hand_present: "Đưa tay giới thiệu sản phẩm", approach: "Tiến gần camera", step_back: "Lùi xa camera",
};
const STYLE_VI: Record<string, string> = { natural: "Tự nhiên", luxury: "Sang trọng", fashion: "Thời trang", dynamic: "Năng động", gentle: "Nhẹ nhàng", professional: "Chuyên nghiệp" };

export default function MotionPage() {
  const { data, error } = useApi<Opts>("/api/videos/options");
  return (
    <div>
      <PageHeader title="AI Motion" description="Thư viện chuyển động cho người mẫu và camera." actions={<Link href="/video/"><Button>Mở Video Generator</Button></Link>} />
      <ErrorBox error={error} />
      {!data && !error && <Loading />}
      {data && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2"><CardTitle>Chuyển động người mẫu (AI)</CardTitle><Badge variant={data.ai.available ? "warning" : "muted"}>{data.ai.status_label}</Badge></div>
              <CardDescription>Model Image-to-Video tạo chuyển động thật từ Master Reference Frame. Ưu tiên chuyển động nhẹ, ổn định để giảm lỗi khuôn mặt và trang phục.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {!data.ai.available && <Alert variant="warning">{data.ai.reason}</Alert>}
              <div className="flex flex-wrap gap-2">{Object.keys(data.ai.motions).map((k) => <Badge key={k} variant="default">{AI_VI[k] ?? k}</Badge>)}</div>
              <div className="text-sm font-medium">Phong cách</div>
              <div className="flex flex-wrap gap-2">{Object.keys(data.ai.styles).map((k) => <Badge key={k} variant="muted">{STYLE_VI[k] ?? k}</Badge>)}</div>
              <p className="text-xs text-slate-500">Mỗi cảnh AI dài tối đa ~5 giây (giới hạn model Wan 2.2 5B). Video dài được ghép từ nhiều cảnh ngắn để giảm nguy cơ thay đổi nhân vật.</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2"><CardTitle>Chuyển động camera (Photo Motion)</CardTitle><Badge variant={data.ffmpeg ? "success" : "danger"}>{data.ffmpeg ? "SẴN SÀNG" : "CẦN FFMPEG"}</Badge></div>
              <CardDescription>Camera zoom / lia trên ảnh tĩnh bằng FFmpeg – chạy trên mọi máy. Đây không phải chuyển động AI.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">{Object.entries(data.motions).map(([k, v]) => <Badge key={k} variant="info">{v}</Badge>)}</CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
