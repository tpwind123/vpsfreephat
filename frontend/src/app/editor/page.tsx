import Link from "next/link";
import { PageHeader, PhaseNotice } from "@/components/common";

export default function EditorPage() {
  return (
    <div>
      <PageHeader title="Video Editor" />
      <PhaseNotice phase={3} title="Trình chỉnh sửa video đầy đủ đang được phát triển">
        Timeline cắt/ghép, phụ đề, chỉnh âm lượng từng đoạn sẽ có ở Phase 3. Hiện tại bạn đã có thể sắp xếp cảnh, thêm chữ, logo, nhạc nền, giọng đọc,
        chọn chuyển cảnh và xuất MP4 ngay trong <Link className="text-indigo-600 underline" href="/video/">Video Generator</Link>.
      </PhaseNotice>
    </div>
  );
}
