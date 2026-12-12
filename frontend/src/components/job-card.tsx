"use client";

import { Ban, Pause, Play, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { api, formatDate } from "@/lib/api";
import type { Job } from "@/lib/types";
import { StatusBadge } from "./common";

export function JobCard({ job, onChange, compact }: { job: Job; onChange?: () => void; compact?: boolean }) {
  const act = async (action: string) => {
    try {
      await api.post(`/api/jobs/${job.id}/${action}`);
    } catch (e) {
      alert((e as Error).message);
    }
    onChange?.();
  };
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-sm font-medium text-slate-800">#{job.id} · {job.title}</div>
          {!compact && <div className="text-xs text-slate-400">{formatDate(job.created_at)} · {job.resource.toUpperCase()}</div>}
        </div>
        <StatusBadge status={job.status} />
      </div>
      {(job.status === "running" || job.status === "queued") && (
        <div className="mt-2">
          <Progress value={job.progress} />
          <div className="mt-1 flex justify-between text-xs text-slate-500">
            <span className="truncate">{job.message || "..."}</span>
            <span>{Math.round(job.progress)}%</span>
          </div>
        </div>
      )}
      {job.status === "failed" && job.error && <div className="mt-2 rounded bg-red-50 p-2 text-xs text-red-700">{job.error}</div>}
      {job.status === "completed" && job.message && !compact && <div className="mt-1 text-xs text-emerald-700">{job.message}</div>}
      <div className="mt-2 flex flex-wrap gap-1.5">
        {job.status === "queued" && <Button size="sm" variant="outline" onClick={() => act("pause")}><Pause />Tạm dừng</Button>}
        {job.status === "paused" && <Button size="sm" variant="outline" onClick={() => act("resume")}><Play />Tiếp tục</Button>}
        {["queued", "paused", "running"].includes(job.status) && (
          <Button size="sm" variant="ghost" onClick={() => act("cancel")}><Ban />Hủy</Button>
        )}
        {["failed", "cancelled"].includes(job.status) && <Button size="sm" variant="outline" onClick={() => act("retry")}><RotateCcw />Thử lại</Button>}
      </div>
    </div>
  );
}
