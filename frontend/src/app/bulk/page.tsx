import Link from "next/link";
import { PageHeader, PhaseNotice } from "@/components/common";

export default function BulkPage() {
  return (
    <div>
      <PageHeader title="Bulk Video Factory" />
      <PhaseNotice phase={3} title="Tạo hàng loạt video đang được phát triển">
        Tạo một người mẫu × nhiều sản phẩm, nhiều phong cách/kịch bản sẽ có ở Phase 3. Nền tảng đã sẵn sàng: hàng đợi tác vụ có giới hạn số tác vụ GPU
        đồng thời, tạm dừng, tiếp tục, hủy, thử lại – xem trang <Link className="text-indigo-600 underline" href="/jobs/">Tác vụ</Link>.
      </PhaseNotice>
    </div>
  );
}
