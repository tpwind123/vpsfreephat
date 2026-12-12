"use client";

import { useState } from "react";
import { EmptyState, ErrorBox, Loading, PageHeader } from "@/components/common";
import { JobCard } from "@/components/job-card";
import { Select } from "@/components/ui/input";
import { useApi } from "@/lib/hooks";
import type { Job } from "@/lib/types";

export default function JobsPage() {
  const [status, setStatus] = useState("");
  const { data, error, reload } = useApi<Job[]>(`/api/jobs?limit=200${status ? `&status=${status}` : ""}`, 2000);
  return (
    <div>
      <PageHeader title="Tác vụ (Job Queue)" description="Theo dõi tiến trình, tạm dừng tác vụ đang chờ, hủy, thử lại. Số tác vụ GPU chạy đồng thời được giới hạn trong Cài đặt để tránh hết VRAM." />
      <Select className="mb-4 w-64" value={status} onChange={(e) => setStatus(e.target.value)}>
        <option value="">Tất cả</option><option value="queued,running,paused">Đang chờ / đang chạy</option>
        <option value="completed">Hoàn thành</option><option value="failed">Lỗi</option><option value="cancelled">Đã hủy</option>
      </Select>
      <ErrorBox error={error} />
      {!data && !error && <Loading />}
      {data?.length === 0 && <EmptyState title="Không có tác vụ" />}
      <div className="grid gap-3 md:grid-cols-2">{data?.map((j) => <JobCard key={j.id} job={j} onChange={reload} />)}</div>
    </div>
  );
}
