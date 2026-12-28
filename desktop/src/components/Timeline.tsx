import { useMemo, useState } from "react";
import { clock, productColor } from "../lib/format";
import { MODES } from "../lib/labels";
import type { Clip, Product, Segment } from "../lib/types";

/** Mỗi sản phẩm một hàng, trục ngang là thời gian buổi live. Khối mờ = đoạn nói về sản phẩm, vạch dưới = clip đề xuất. */
export function Timeline({ duration, products, segments, clips, selected, onSelect }: {
  duration: number; products: Product[]; segments: Segment[]; clips: Clip[]; selected: string | null; onSelect: (s: Segment) => void;
}) {
  const [tip, setTip] = useState<{ x: number; y: number; seg: Segment; name: string } | null>(null);
  const ticks = useMemo(() => {
    const step = [10, 30, 60, 300, 600, 900, 1800, 3600].find((s) => duration / s <= 9) ?? 7200;
    return Array.from({ length: Math.floor(duration / step) + 1 }, (_, i) => i * step);
  }, [duration]);
  const pct = (t: number) => `${(t / duration) * 100}%`;
  const rows = [...products.map((p, i) => ({ id: p.id as string | null, name: p.name, color: productColor(i) })),
    ...(segments.some((s) => !s.product_id) ? [{ id: null, name: "Chưa rõ sản phẩm", color: productColor(-1) }] : [])];
  return (
    <div className="relative">
      <div className="grid grid-cols-[180px_1fr] gap-x-3 gap-y-1.5">
        {rows.map((r) => {
          const own = segments.filter((s) => s.product_id === r.id);
          return (
            <div key={r.id ?? "none"} className="contents">
              <span className="flex h-9 min-w-0 items-center gap-2">
                <span className="size-2.5 shrink-0 rounded-sm" style={{ background: r.color }} aria-hidden />
                <span className="truncate text-[13px]" title={r.name}>{r.name}</span>
              </span>
              <div className="relative h-9 rounded bg-bg">
                {ticks.map((t) => <span key={t} className="absolute inset-y-0 w-px bg-line" style={{ left: pct(t) }} aria-hidden />)}
                {own.map((s) => (
                  <button key={s.id} type="button" onClick={() => onSelect(s)}
                    onMouseEnter={(e) => { const b = e.currentTarget.getBoundingClientRect(); setTip({ x: b.left + b.width / 2, y: b.top, seg: s, name: r.name }); }}
                    onMouseLeave={() => setTip(null)}
                    aria-label={`${r.name}, ${clock(s.start)} đến ${clock(s.end)}, độ tin cậy ${Math.round(s.confidence * 100)}%${s.needs_review ? ", cần xác nhận" : ""}`}
                    className={`absolute top-1.5 h-4 min-w-1.5 rounded ${s.id === selected ? "ring-2 ring-ink" : "hover:brightness-125"}`}
                    style={{ left: pct(s.start), width: `calc(${pct(s.end - s.start)} - 2px)`, background: s.needs_review ? `repeating-linear-gradient(45deg, ${r.color} 0 4px, transparent 4px 8px)` : r.color, border: s.needs_review ? `1px solid ${r.color}` : undefined }} />
                ))}
                {clips.filter((c) => c.product_id === r.id && c.status !== "rejected").map((c) => (
                  <span key={c.id} aria-hidden className="absolute bottom-1.5 h-1 min-w-1 rounded-full bg-ink/70" style={{ left: pct(c.start), width: `calc(${pct(c.end - c.start)} - 1px)` }} />
                ))}
              </div>
            </div>
          );
        })}
        <span />
        <div className="relative h-5 text-xs text-muted tabular-nums" aria-hidden>
          {ticks.filter((t) => t / duration < 0.96).map((t) => <span key={t} className="absolute" style={{ left: pct(t) }}>{clock(t)}</span>)}
        </div>
      </div>
      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[13px] text-muted">
        <span className="flex items-center gap-2"><span className="h-3 w-5 rounded bg-(--p0)" />Đoạn nói về sản phẩm</span>
        <span className="flex items-center gap-2"><span className="h-3 w-5 rounded border border-(--p0)" style={{ background: "repeating-linear-gradient(45deg, var(--p0) 0 4px, transparent 4px 8px)" }} />Chưa chắc, cần xác nhận</span>
        <span className="flex items-center gap-2"><span className="h-1 w-5 rounded-full bg-ink/70" />Clip đề xuất</span>
      </div>
      {tip && (
        <div role="tooltip" className="card pointer-events-none fixed z-40 -translate-x-1/2 -translate-y-[calc(100%+8px)] px-3 py-2 text-[13px] shadow-xl" style={{ left: tip.x, top: tip.y }}>
          <p className="font-semibold">{tip.name}</p>
          <p className="text-muted tabular-nums">{clock(tip.seg.start)}–{clock(tip.seg.end)} · tin cậy {Math.round(tip.seg.confidence * 100)}%</p>
          {!!tip.seg.evidence.modes?.length && <p className="text-muted">Dựa vào {tip.seg.evidence.modes.map((m) => MODES[m] ?? m).join(", ")}</p>}
        </div>
      )}
    </div>
  );
}
