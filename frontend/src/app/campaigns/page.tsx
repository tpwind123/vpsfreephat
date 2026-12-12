import { PageHeader, PhaseNotice } from "@/components/common";

export default function CampaignsPage() {
  return (
    <div>
      <PageHeader title="Campaign Manager" />
      <PhaseNotice phase={3} title="Quản lý chiến dịch Affiliate đang được phát triển">
        Tạo chiến dịch, gom sản phẩm – người mẫu – kịch bản – video và xuất theo chiến dịch sẽ có ở Phase 3. Cơ sở dữ liệu đã có bảng dự án (projects) để liên kết video.
      </PhaseNotice>
    </div>
  );
}
