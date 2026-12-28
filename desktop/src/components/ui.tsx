import { type LucideIcon, X } from "lucide-react";
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useRef, useState } from "react";
import type { Tone } from "../lib/labels";
import { useToasts } from "../lib/store";

type Variant = "primary" | "plain" | "ghost" | "danger";
const VARIANT: Record<Variant, string> = {
  primary: "bg-accent text-accent-ink font-semibold hover:brightness-110",
  plain: "border border-line bg-raised text-ink hover:border-muted",
  ghost: "text-muted hover:bg-raised hover:text-ink",
  danger: "border border-bad/50 text-bad hover:bg-bad/10",
};
export function Button({ variant = "plain", icon: Icon, busy, small, className = "", children, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant; icon?: LucideIcon; busy?: boolean; small?: boolean;
}) {
  return (
    <button type="button" {...p} disabled={p.disabled || busy}
      className={`inline-flex shrink-0 items-center justify-center gap-2 rounded-md whitespace-nowrap transition disabled:cursor-not-allowed disabled:opacity-45 ${small ? "h-8 px-2.5 text-[13px]" : "h-9 px-3.5"} ${VARIANT[variant]} ${className}`}>
      {Icon && <Icon size={small ? 15 : 17} className={busy ? "animate-pulse" : ""} aria-hidden />}
      {children}
    </button>
  );
}
export function IconButton({ icon: Icon, label, className = "", ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return (
    <button type="button" aria-label={label} title={label} {...p}
      className={`inline-flex size-8 shrink-0 items-center justify-center rounded-md text-muted transition hover:bg-raised hover:text-ink disabled:cursor-not-allowed disabled:opacity-40 ${className}`}>
      <Icon size={17} aria-hidden />
    </button>
  );
}

const TONE: Record<Tone, string> = {
  ok: "bg-ok/15 text-ok", warn: "bg-warn/15 text-warn", bad: "bg-bad/15 text-bad", info: "bg-info/15 text-info", muted: "bg-raised text-muted",
};
export const Badge = ({ tone = "muted", children }: { tone?: Tone; children: ReactNode }) => (
  <span className={`inline-flex shrink-0 items-center rounded px-1.5 py-0.5 text-xs font-medium whitespace-nowrap ${TONE[tone]}`}>{children}</span>
);

export function Progress({ value, tone = "accent", label }: { value: number; tone?: "accent" | "muted" | "bad"; label: string }) {
  const pct = Math.round(Math.min(1, Math.max(0, value)) * 100);
  return (
    <div role="progressbar" aria-label={label} aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} className="h-1.5 w-full overflow-hidden rounded-full bg-raised">
      <div className={`h-full rounded-full transition-[width] duration-500 ${tone === "accent" ? "bg-accent" : tone === "bad" ? "bg-bad" : "bg-muted"}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function Page({ title, note, actions, children }: { title: string; note?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-[1500px] px-7 pt-6 pb-16">
      <header className="mb-5 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h1 className="text-[22px] leading-8 font-semibold">{title}</h1>
          {note && <div className="mt-0.5 max-w-[75ch] text-muted">{note}</div>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
}
export const Section = ({ title, actions, children, className = "" }: { title: string; actions?: ReactNode; children: ReactNode; className?: string }) => (
  <section className={`card ${className}`}>
    <div className="flex min-h-12 flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2">
      <h2 className="font-semibold">{title}</h2>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
    <div className="p-4">{children}</div>
  </section>
);
export const Empty = ({ icon: Icon, title, children, action }: { icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode }) => (
  <div className="flex flex-col items-center rounded-lg border border-dashed border-line px-6 py-14 text-center">
    <Icon size={30} className="mb-3 text-muted" aria-hidden />
    <p className="font-semibold">{title}</p>
    {children && <div className="mt-1 max-w-[56ch] text-muted">{children}</div>}
    {action && <div className="mt-4 flex gap-2">{action}</div>}
  </div>
);
export const Notice = ({ tone, title, children, action }: { tone: Tone; title: string; children?: ReactNode; action?: ReactNode }) => (
  <div className={`flex flex-wrap items-center justify-between gap-3 rounded-lg px-4 py-3 ${TONE[tone]}`}>
    <div className="min-w-0 flex-1 basis-80">
      <p className="font-semibold">{title}</p>
      {children && <div className="text-ink/85">{children}</div>}
    </div>
    {action}
  </div>
);
export const Loading = ({ what = "dữ liệu" }: { what?: string }) => <p className="py-10 text-center text-muted">Đang tải {what}…</p>;

export function Field({ label, hint, children, className = "" }: { label: string; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <label className={`block ${className}`}>
      <span className="label">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[13px] text-muted">{hint}</span>}
    </label>
  );
}
export function Toggle({ checked, onChange, children, disabled }: { checked: boolean; onChange: (v: boolean) => void; children: ReactNode; disabled?: boolean }) {
  return (
    <label className={`flex items-start gap-2.5 ${disabled ? "opacity-50" : "cursor-pointer"}`}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="mt-[3px] size-4 shrink-0 accent-(--accent)" />
      <span className="min-w-0">{children}</span>
    </label>
  );
}
export function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: [T, string][]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="group" aria-label={label} className="inline-flex flex-wrap rounded-md border border-line bg-bg p-0.5">
      {options.map(([v, text]) => (
        <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}
          className={`h-7.5 rounded px-3 text-[13px] whitespace-nowrap ${v === value ? "bg-raised font-semibold text-ink" : "text-muted hover:text-ink"}`}>
          {text}
        </button>
      ))}
    </div>
  );
}
/** Ô số: chỉ gửi giá trị khi rời ô hoặc nhấn Enter, để không lưu số đang gõ dở. */
export function NumberInput({ value, onCommit, min, max, step = 1, ...p }: { value: number; onCommit: (v: number) => void; min: number; max: number; step?: number; "aria-label"?: string }) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  const commit = () => {
    const v = Number(text);
    if (!text.trim() || !Number.isFinite(v)) return setText(String(value));
    const c = Math.min(max, Math.max(min, v));
    setText(String(c));
    if (c !== value) onCommit(c);
  };
  return <input {...p} type="number" className="field tabular-nums" value={text} min={min} max={max} step={step}
    onChange={(e) => setText(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === "Enter" && commit()} />;
}

export function Modal({ title, onClose, children, footer, wide }: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={(e) => { e.preventDefault(); onClose(); }} onMouseDown={(e) => e.target === ref.current && onClose()} aria-label={title}
      className={`card m-auto max-h-[92vh] w-[calc(100vw-48px)] text-ink shadow-2xl backdrop:bg-black/60 ${wide ? "max-w-4xl" : "max-w-lg"}`}>
      <div className="flex max-h-[92vh] flex-col">
        <div className="flex items-center justify-between gap-3 border-b border-line py-2.5 pr-3 pl-5">
          <h2 className="min-w-0 truncate text-base font-semibold">{title}</h2>
          <IconButton icon={X} label="Đóng" onClick={onClose} />
        </div>
        <div className="min-h-0 overflow-y-auto p-5">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-line px-5 py-3">{footer}</div>}
      </div>
    </dialog>
  );
}
export function Confirm({ title, yes, danger, busy, onYes, onClose, children }: {
  title: string; yes: string; danger?: boolean; busy?: boolean; onYes: () => void; onClose: () => void; children: ReactNode;
}) {
  return (
    <Modal title={title} onClose={onClose} footer={<><Button onClick={onClose}>Quay lại</Button><Button variant={danger ? "danger" : "primary"} busy={busy} onClick={onYes}>{yes}</Button></>}>
      <div className="space-y-3">{children}</div>
    </Modal>
  );
}

export function Toasts() {
  const { items, close } = useToasts();
  return (
    <div aria-live="polite" popover="manual" ref={(el) => { if (el && items.length) { el.hidePopover?.(); el.showPopover?.(); } }}
      className="fixed inset-auto top-4 left-1/2 m-0 w-96 -translate-x-1/2 flex-col gap-2 border-0 bg-transparent p-0 [&:popover-open]:flex">
      {items.map((t) => (
        <div key={t.id} role={t.kind === "bad" ? "alert" : "status"} className={`card flex items-start gap-3 border-l-4 py-3 pr-2 pl-4 text-ink shadow-xl ${t.kind === "bad" ? "border-l-bad" : t.kind === "ok" ? "border-l-ok" : "border-l-info"}`}>
          <div className="min-w-0 flex-1 break-words">
            <p className="font-medium">{t.text}</p>
            {t.hint && <p className="text-[13px] text-muted">{t.hint}</p>}
          </div>
          <IconButton icon={X} label="Đóng thông báo" onClick={() => close(t.id)} />
        </div>
      ))}
    </div>
  );
}
