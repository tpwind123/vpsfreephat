"use client";

import { Construction, ImagePlus, Loader2 } from "lucide-react";
import * as React from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { fileUrl } from "@/lib/api";
import { cn } from "@/lib/utils";

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-sm text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("size-4 animate-spin", className)} />;
}

export function Loading({ text = "Đang tải..." }: { text?: string }) {
  return (
    <div className="flex items-center gap-2 py-10 text-sm text-slate-500">
      <Spinner /> {text}
    </div>
  );
}

export function ErrorBox({ error }: { error: string | null | undefined }) {
  if (!error) return null;
  return <Alert variant="danger">{error}</Alert>;
}

export function EmptyState({ icon: Icon = ImagePlus, title, children }: { icon?: React.ElementType; title: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
      <Icon className="mb-3 size-10 text-slate-300" />
      <div className="font-medium text-slate-700">{title}</div>
      {children && <div className="mt-2 text-sm text-slate-500">{children}</div>}
    </div>
  );
}

const STATUS: Record<string, { label: string; variant: "default" | "success" | "warning" | "danger" | "muted" | "info" }> = {
  queued: { label: "Đang chờ", variant: "muted" },
  paused: { label: "Tạm dừng", variant: "warning" },
  running: { label: "Đang chạy", variant: "info" },
  processing: { label: "Đang xử lý", variant: "info" },
  completed: { label: "Hoàn thành", variant: "success" },
  failed: { label: "Lỗi", variant: "danger" },
  cancelled: { label: "Đã hủy", variant: "muted" },
  PASSED: { label: "PASSED", variant: "success" },
  WARNING: { label: "WARNING", variant: "warning" },
  FAILED: { label: "FAILED", variant: "danger" },
  NEEDS_REVIEW: { label: "NEEDS_REVIEW", variant: "warning" },
  NOT_CHECKED: { label: "Chưa kiểm tra QC", variant: "muted" },
};

export function StatusBadge({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status, variant: "muted" as const };
  return <Badge variant={s.variant}>{s.label}</Badge>;
}

export function EngineBadge({ ok, label }: { ok?: boolean; label: string }) {
  return <Badge variant={ok ? "success" : label.includes("CHƯA TRIỂN KHAI") ? "muted" : "warning"}>{label}</Badge>;
}

export function PhaseNotice({ phase, title, children }: { phase: number; title: string; children?: React.ReactNode }) {
  return (
    <Card>
      <CardContent className="flex flex-col items-center px-6 py-12 text-center">
        <Construction className="mb-3 size-12 text-amber-500" />
        <Badge variant="warning" className="mb-2">Phase {phase} – CHƯA TRIỂN KHAI</Badge>
        <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
        <div className="mt-2 max-w-2xl text-sm text-slate-500">{children}</div>
      </CardContent>
    </Card>
  );
}

export function Thumb({ url, alt = "", className, onClick, selected, badge }: {
  url?: string | null; alt?: string; className?: string; onClick?: () => void; selected?: boolean; badge?: React.ReactNode;
}) {
  return (
    <div
      onClick={onClick}
      className={cn(
        "group relative overflow-hidden rounded-lg border bg-slate-100",
        onClick && "cursor-pointer",
        selected ? "border-indigo-600 ring-2 ring-indigo-500" : "border-slate-200 hover:border-slate-400",
        className,
      )}
    >
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={fileUrl(url)} alt={alt} className="aspect-[3/4] w-full object-cover" loading="lazy" />
      ) : (
        <div className="flex aspect-[3/4] items-center justify-center text-slate-300">
          <ImagePlus className="size-8" />
        </div>
      )}
      {badge && <div className="absolute left-1.5 top-1.5">{badge}</div>}
    </div>
  );
}

export function StatCard({ label, value, icon: Icon, hint }: { label: string; value: React.ReactNode; icon: React.ElementType; hint?: string }) {
  return (
    <Card>
      <CardContent className="flex items-center gap-4 p-5">
        <div className="flex size-11 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
          <Icon className="size-5" />
        </div>
        <div className="min-w-0">
          <div className="text-2xl font-bold text-slate-900">{value}</div>
          <div className="truncate text-xs text-slate-500">{label}</div>
          {hint && <div className="truncate text-[11px] text-slate-400">{hint}</div>}
        </div>
      </CardContent>
    </Card>
  );
}
