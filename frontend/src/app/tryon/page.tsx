"use client";

import { PageHeader } from "@/components/common";
import { TryOnPanel } from "@/components/tryon-panel";

export default function TryOnPage() {
  return (
    <div>
      <PageHeader title="Virtual Try-On Pro" description="Upload người mẫu + sản phẩm, AI thay trang phục, so sánh trước/sau và chọn Master Reference Frame." />
      <TryOnPanel />
    </div>
  );
}
