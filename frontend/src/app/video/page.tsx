"use client";

import { useState } from "react";
import { PageHeader } from "@/components/common";
import { TalentProductPicker } from "@/components/selectors";
import { Card, CardContent } from "@/components/ui/card";
import { VideoBuilder } from "@/components/video-builder";

export default function VideoGeneratorPage() {
  const [talentId, setTalentId] = useState<number | null>(null);
  const [productId, setProductId] = useState<number | null>(null);
  return (
    <div>
      <PageHeader title="Video Generator" description="Tạo video từ Master Reference Frame: Photo Motion Video (FFmpeg) hoặc AI Generated Video (Image-to-Video). Hai loại được ghi nhãn rõ ràng, không đánh đồng." />
      <Card className="mb-6"><CardContent className="pt-5"><TalentProductPicker talentId={talentId} productId={productId} onTalent={setTalentId} onProduct={setProductId} /></CardContent></Card>
      <VideoBuilder key={`${talentId}-${productId}`} talentId={talentId} productId={productId} />
    </div>
  );
}
