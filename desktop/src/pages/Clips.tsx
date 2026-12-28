import { Check, Clapperboard, Download, Pencil, Play, RotateCcw, X } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ClipPlayer } from "../components/ClipPlayer";
import { ExportDialog, ProjectPicker, Thumb, useCurrentProject } from "../components/shared";
import { Badge, Button, Empty, IconButton, Loading, Modal, Page, Segmented } from "../components/ui";
import { post } from "../lib/api";
import { cropCenter } from "../lib/crop";
import { clock, productColor } from "../lib/format";
import { CLIP_STATUS, SCORE_PARTS } from "../lib/labels";
import { useAct, useClip, useClips, useProducts, useProject } from "../lib/queries";
import type { Clip, ProjectDetail } from "../lib/types";

type Filter = "open" | "draft" | "review" | "approved" | "rejected";
const PASS: Record<Filter, (c: Clip) => boolean> = {
  open: (c) => c.status !== "rejected", draft: (c) => c.status === "draft", review: (c) => c.needs_review && c.status === "draft",
  approved: (c) => c.status === "approved", rejected: (c) => c.status === "rejected",
};

export function Clips() {
  const nav = useNavigate();
  const { id } = useCurrentProject();
  const { data: p } = useProject(id);
  const { data: clips, isLoading } = useClips(id);
  const { data: products = [] } = useProducts(id);
  const [filter, setFilter] = useState<Filter>("open");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [view, setView] = useState<string | null>(null);
  const [exporting, setExporting] = useState<Clip[] | null>(null);
  const bulk = useAct((b: { ids: string[]; status: Clip["status"] }) => post("/api/clips/bulk", b), { refresh: [["clips", id], ["projects"], ["clip"]] });

  const groups = useMemo(() => {
    const shown = (clips ?? []).filter(PASS[filter]);
    const live = products.filter((x) => x.status !== "rejected");
    return [...live.map((x, i) => ({ id: x.id as string | null, name: x.name, review: x.status === "needs_review", color: productColor(i) })), { id: null, name: "Chưa gán sản phẩm", review: false, color: productColor(-1) }]
      .map((g) => ({ ...g, clips: shown.filter((c) => (live.some((x) => x.id === c.product_id) ? c.product_id : null) === g.id).sort((a, b) => b.score - a.score) }))
      .filter((g) => g.clips.length);
  }, [clips, products, filter]);

  const n = (f: Filter) => (clips ?? []).filter(PASS[f]).length;
  const approved = (clips ?? []).filter(PASS.approved);
  const chosen = (clips ?? []).filter((c) => picked.has(c.id));
  const toggle = (ids: string[], on: boolean) => setPicked((s) => { const t = new Set(s); for (const x of ids) if (on) t.add(x); else t.delete(x); return t; });
  const mark = (ids: string[], status: Clip["status"]) => bulk.mutate({ ids, status });

  if (id && isLoading) return <Loading what="clip" />;
  if (!id || !clips?.length) return (
    <Page title="Thư viện clip" actions={<ProjectPicker />}>
      <Empty icon={Clapperboard} title="Chưa có clip" action={<Button variant="primary" onClick={() => nav(id ? "/analysis" : "/import")}>{id ? "Mở phân tích" : "Nhập video"}</Button>}>Clip đề xuất xuất hiện ở đây sau khi phân tích xong.</Empty>
    </Page>
  );
  return (
    <Page title="Thư viện clip" note={p?.name} actions={<><ProjectPicker />
      {n("draft") > 0 && <Button icon={Check} busy={bulk.isPending} onClick={() => mark(clips.filter((c) => PASS.draft(c) && !c.needs_review).map((c) => c.id), "approved")}>Duyệt mọi clip chắc chắn</Button>}
      <Button variant="primary" icon={Download} disabled={!approved.length} onClick={() => setExporting(approved)}>Xuất {approved.length || ""} clip đã duyệt</Button></>}>
      <div className="mb-5">
        <Segmented label="Lọc clip" value={filter} onChange={setFilter}
          options={[["open", `Tất cả (${n("open")})`], ["draft", `Chờ duyệt (${n("draft")})`], ["review", `Cần xác nhận (${n("review")})`], ["approved", `Đã duyệt (${n("approved")})`], ["rejected", `Đã loại (${n("rejected")})`]]} />
      </div>
      {!groups.length && <p className="py-12 text-center text-muted">Không có clip nào trong mục này.</p>}
      <div className="space-y-8">
        {groups.map((g) => {
          const ids = g.clips.map((c) => c.id);
          return (
            <section key={g.id ?? "none"} aria-label={g.name}>
              <div className="mb-3 flex flex-wrap items-center gap-3">
                <span className="size-3 rounded-sm" style={{ background: g.color }} aria-hidden />
                <h2 className="text-base font-semibold">{g.name}</h2>
                <span className="text-muted">{g.clips.length} clip</span>
                {g.review && <Button small variant="ghost" className="text-warn" onClick={() => nav("/analysis")}>Chưa chắc tên sản phẩm, xem bằng chứng</Button>}
                <span className="flex-1" />
                <Button small variant="ghost" onClick={() => toggle(ids, !ids.every((x) => picked.has(x)))}>{ids.every((x) => picked.has(x)) ? "Bỏ chọn" : "Chọn cả nhóm"}</Button>
                {ids.some((x) => clips.find((c) => c.id === x)?.status !== "approved") && <Button small icon={Check} onClick={() => mark(ids, "approved")}>Duyệt cả nhóm</Button>}
              </div>
              <ul className="grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(330px,1fr))]">
                {g.clips.map((c) => <ClipCard key={c.id} c={c} pid={id} picked={picked.has(c.id)} onPick={(v) => toggle([c.id], v)} onView={() => setView(c.id)} onMark={(s) => mark([c.id], s)} />)}
              </ul>
            </section>
          );
        })}
      </div>
      {chosen.length > 0 && (
        <div role="region" aria-label="Clip đang chọn" className="card sticky bottom-4 z-10 mx-auto mt-8 flex w-fit items-center gap-2 bg-raised px-4 py-2.5 shadow-xl">
          <span className="mr-2 font-medium">Đã chọn {chosen.length}</span>
          <Button small icon={Check} onClick={() => { mark([...picked], "approved"); setPicked(new Set()); }}>Duyệt</Button>
          <Button small icon={X} onClick={() => { mark([...picked], "rejected"); setPicked(new Set()); }}>Loại</Button>
          <Button small variant="primary" icon={Download} onClick={() => setExporting(chosen)}>Xuất</Button>
          <Button small variant="ghost" onClick={() => setPicked(new Set())}>Bỏ chọn</Button>
        </div>
      )}
      {view && p && <Viewer id={view} p={p} order={groups.flatMap((g) => g.clips.map((c) => c.id))} onGo={setView} onMark={mark} onClose={() => setView(null)} />}
      {exporting && <ExportDialog clips={exporting} onClose={() => setExporting(null)} />}
    </Page>
  );
}

function ClipCard({ c, pid, picked, onPick, onView, onMark }: { c: Clip; pid: string; picked: boolean; onPick: (v: boolean) => void; onView: () => void; onMark: (s: Clip["status"]) => void }) {
  const nav = useNavigate();
  const [text, tone] = CLIP_STATUS[c.status];
  return (
    <li className={`card flex gap-3 p-3 ${picked ? "border-accent" : ""}`}>
      <button type="button" onClick={onView} aria-label={`Xem ${c.title}`} className="group relative h-40 w-22.5 shrink-0 overflow-hidden rounded-md">
        <Thumb pid={pid} t={c.start + 1} center={cropCenter(c.crop, 1)} className="h-full w-full" />
        <span className="absolute inset-0 flex items-center justify-center bg-black/25 opacity-0 transition group-hover:opacity-100 group-focus-visible:opacity-100"><Play className="fill-white text-white" size={26} aria-hidden /></span>
        <span className="absolute right-1 bottom-1 rounded bg-black/75 px-1 text-xs text-white tabular-nums">{clock(c.end - c.start)}</span>
      </button>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-start gap-2">
          <h3 className="line-clamp-2 min-w-0 flex-1 font-medium" title={c.title}>{c.title}</h3>
          <input type="checkbox" aria-label={`Chọn ${c.title}`} checked={picked} onChange={(e) => onPick(e.target.checked)} className="mt-0.5 size-4 accent-(--accent)" />
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-1.5">
          <Badge tone={tone}>{text}</Badge>
          {c.needs_review && c.status === "draft" && <Badge tone="warn">Cần xác nhận</Badge>}
          {c.exported && <Badge tone="info">Đã xuất</Badge>}
          <span className="text-[13px] text-muted" title="Điểm tiềm năng do AI chấm, tối đa 100">{Math.round(c.score)} điểm</span>
        </div>
        <p className="mt-1.5 line-clamp-2 text-[13px] text-muted">{c.text}</p>
        <div className="mt-auto flex items-center pt-1.5">
          {c.status !== "approved" && <Button small variant="ghost" className="text-ok" icon={Check} onClick={() => onMark("approved")}>Duyệt</Button>}
          {c.status !== "draft" && <Button small variant="ghost" icon={RotateCcw} onClick={() => onMark("draft")}>{c.status === "approved" ? "Bỏ duyệt" : "Khôi phục"}</Button>}
          <Button small variant="ghost" icon={Pencil} onClick={() => nav(`/editor/${c.id}`)}>Sửa</Button>
          {c.status !== "rejected" && <IconButton icon={X} label={`Loại ${c.title}`} className="ml-auto" onClick={() => onMark("rejected")} />}
        </div>
      </div>
    </li>
  );
}

/** Xem và duyệt liên tục bằng phím: A duyệt, X loại, ← → chuyển clip. */
function Viewer({ id, p, order, onGo, onMark, onClose }: { id: string; p: ProjectDetail; order: string[]; onGo: (id: string) => void; onMark: (ids: string[], s: Clip["status"]) => void; onClose: () => void }) {
  const nav = useNavigate();
  const { data: c } = useClip(id);
  const [list] = useState(order);
  const i = list.indexOf(id);
  const step = (d: number) => { const to = list[i + d]; if (to) onGo(to); };
  const decide = (s: Clip["status"]) => { onMark([id], s); if (list[i + 1]) step(1); else onClose(); };
  return (
    <Modal wide title={c?.title ?? "Clip"} onClose={onClose}
      footer={<><span className="mr-auto self-center text-[13px] text-muted">Clip {i + 1}/{list.length}. Phím tắt: A duyệt, X loại, ← → chuyển clip</span>
        <Button icon={Pencil} onClick={() => nav(`/editor/${id}`)}>Sửa</Button><Button icon={X} onClick={() => decide("rejected")}>Loại</Button><Button variant="primary" icon={Check} onClick={() => decide("approved")}>Duyệt</Button></>}>
      <div tabIndex={-1} className="outline-none" ref={(el) => { if (el && !el.contains(document.activeElement)) el.focus(); }}
        onKeyDown={(e) => {
          if (e.target instanceof HTMLInputElement) return;
          const k = e.key.toLowerCase();
          if (k === "a") decide("approved"); else if (k === "x") decide("rejected"); else if (k === "arrowright") step(1); else if (k === "arrowleft") step(-1);
        }}>
        {!c || c.id !== id ? <Loading what="clip" /> : (
          <div className="grid gap-6 md:grid-cols-[auto_1fr]">
            <div className="w-[min(340px,60vw)]"><ClipPlayer clip={c} project={p} maxHeight="62vh" /></div>
            <div className="space-y-4">
              <p><span className="text-3xl font-semibold tabular-nums">{Math.round(c.score)}</span> <span className="text-muted">/100 điểm tiềm năng</span></p>
              <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-[13px]">
                {Object.entries(c.score_parts).filter(([k]) => SCORE_PARTS[k]).map(([k, v]) => <div key={k} className="contents"><dt className="text-muted">{SCORE_PARTS[k]}</dt><dd className="tabular-nums">{Math.round(v * 100)}%</dd></div>)}
              </dl>
              <p className="max-h-60 overflow-y-auto">{c.text}</p>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
}
