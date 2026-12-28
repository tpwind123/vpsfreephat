import { Check, ChevronRight, Circle, CircleAlert, FolderOpen, Gauge, LoaderCircle, Merge, Minus, Pencil, Play, RotateCw, Search, Upload, X } from "lucide-react";
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ClipPlayer, type PlayerHandle } from "../components/ClipPlayer";
import { JobCard, Meta, ModelGate, ProjectPicker, Thumb, useCurrentProject, useSpeechModel } from "../components/shared";
import { Timeline } from "../components/Timeline";
import { Badge, Button, Confirm, Empty, IconButton, Loading, Modal, Notice, Page, Section, Segmented } from "../components/ui";
import { patch, post } from "../lib/api";
import { bytes, clock, length } from "../lib/format";
import { MODES, PRODUCT_STATUS, STAGE_STATUS } from "../lib/labels";
import { pickFile, VIDEO_EXT } from "../lib/native";
import { isActive, useAct, useClips, useJobs, useProducts, useProject, useSegments, useTranscript } from "../lib/queries";
import type { Clip, Job, Product, ProjectDetail, Segment, Stage } from "../lib/types";

export function Analysis() {
  const nav = useNavigate();
  const { id, loading } = useCurrentProject();
  const { data: p } = useProject(id);
  const { data: jobs = [] } = useJobs();
  const { ready } = useSpeechModel();
  const analyze = useAct((from: string | null) => post(`/api/projects/${id}/analyze`, { from_stage: from }), { refresh: [["jobs"], ["project", id]] });
  const relink = useAct((path: string) => post(`/api/projects/${id}/relink`, { path }), { ok: "Đã nối lại video gốc.", refresh: [["project", id], ["projects"]] });
  if (!id) return loading ? <Loading /> : (
    <Page title="Phân tích AI"><Empty icon={Gauge} title="Chưa có video để phân tích" action={<Button variant="primary" icon={Upload} onClick={() => nav("/import")}>Nhập video</Button>} /></Page>
  );
  if (!p) return <Loading what="dự án" />;
  const job = jobs.find((j) => j.project_id === id && ["analyze", "url_import"].includes(j.kind) && (isActive(j) || ["interrupted", "error"].includes(j.status)));
  const failed = job && !isActive(job) && jobs.find((j) => j.project_id === id && j.kind === job.kind) !== job ? undefined : job;
  const v = p.media_info.video;
  const busy = !!job && isActive(job);
  return (
    <Page title={p.name}
      note={<Meta items={[p.duration > 0 && length(p.duration), v && `${v.width}×${v.height}`, v && `${v.fps.toFixed(0)} khung hình/giây`, p.source_size > 0 && bytes(p.source_size)]} />}
      actions={<><ProjectPicker />
        {!!p.source_path && <Button icon={p.clips ? RotateCw : Play} variant={p.clips ? "plain" : "primary"} disabled={busy || !ready || !p.source_exists} busy={analyze.isPending} onClick={() => analyze.mutate(null)}>{p.clips ? "Phân tích lại" : "Phân tích"}</Button>}
        {p.clips > 0 && !busy && <Button variant="primary" icon={ChevronRight} onClick={() => nav("/clips")}>Duyệt {p.clips} clip</Button>}</>}>
      <ModelGate />
      <div className="space-y-5">
        {!!p.source_path && !p.source_exists && (
          <Notice tone="bad" title="Không tìm thấy video gốc" action={<Button icon={FolderOpen} onClick={async () => { const f = await pickFile(VIDEO_EXT); if (f) relink.mutate(f); }}>Chỉ lại vị trí</Button>}>
            <span className="break-all">{p.source_path}</span>
          </Notice>
        )}
        {failed && <div className="card p-4"><JobCard job={failed} showProject={false} /></div>}
        <Stages stages={p.stages} job={busy ? job : undefined} onRerun={busy || !ready ? undefined : (s) => analyze.mutate(s)} />
        {p.stages.some((s) => s.id === "segment" && s.status === "done") && <Results key={id} p={p} />}
      </div>
    </Page>
  );
}

const ICON: Record<string, typeof Check> = { pending: Circle, running: LoaderCircle, done: Check, error: CircleAlert, skipped: Minus };
function Stages({ stages, job, onRerun }: { stages: Stage[]; job?: Job; onRerun?: (id: string) => void }) {
  const done = stages.filter((s) => ["done", "skipped"].includes(s.status)).length;
  const [ask, setAsk] = useState<Stage | null>(null);
  return (
    <Section title={`Các bước xử lý (${done}/${stages.length})`}>
      <ol className="grid gap-x-6 gap-y-1 [grid-template-columns:repeat(auto-fill,minmax(270px,1fr))]">
        {stages.map((s, i) => {
          const status = job && job.stage === s.id ? "running" : s.status === "running" && !job ? "pending" : s.status;
          const [text, tone] = STAGE_STATUS[status] ?? STAGE_STATUS.pending;
          const Icon = ICON[status] ?? Circle;
          return (
            <li key={s.id} className="group flex h-9 items-center gap-2.5" title={s.error || undefined}>
              <Icon size={17} aria-hidden className={{ ok: "text-ok", warn: "text-warn", bad: "text-bad", info: "animate-spin text-info", muted: "text-muted" }[tone]} />
              <span className={`min-w-0 flex-1 truncate ${status === "pending" ? "text-muted" : ""}`}>{i + 1}. {s.label}</span>
              <span className="sr-only">{text}</span>
              {s.metrics.seconds !== undefined && status !== "running" && <span className="text-[13px] text-muted tabular-nums">{Number(s.metrics.seconds).toLocaleString("vi-VN")} giây</span>}
              {onRerun && s.status === "done" && <IconButton icon={RotateCw} label={`Chạy lại từ bước ${s.label}`} className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100" onClick={() => setAsk(s)} />}
            </li>
          );
        })}
      </ol>
      {ask && onRerun && (
        <Confirm title={`Chạy lại từ bước “${ask.label}”?`} yes="Chạy lại" onClose={() => setAsk(null)} onYes={() => { onRerun(ask.id); setAsk(null); }}>
          <p>Bước này và các bước sau nó sẽ tính lại. Clip bạn đã duyệt hoặc chỉnh sửa được giữ nguyên.</p>
        </Confirm>
      )}
    </Section>
  );
}

function Results({ p }: { p: ProjectDetail }) {
  const { data: all = [] } = useProducts(p.id);
  const { data: segments = [] } = useSegments(p.id);
  const { data: clips = [] } = useClips(p.id);
  const [seg, setSeg] = useState<Segment | null>(null);
  const products = all.filter((x) => x.status !== "rejected");
  const review = products.filter((x) => x.status === "needs_review");
  const open = segments.find((s) => s.id === seg?.id);
  return (
    <>
      {review.length > 0 && <Notice tone="warn" title={`${review.length} sản phẩm AI chưa chắc chắn`}>Kiểm tra bằng chứng bên dưới rồi xác nhận, đổi tên hoặc bỏ.</Notice>}
      <Section title="Sản phẩm theo thời gian">
        {segments.length ? <Timeline duration={p.duration} products={products} segments={segments} clips={clips} selected={open?.id ?? null} onSelect={setSeg} />
          : <p className="text-muted">AI không tìm thấy đoạn nào giới thiệu sản phẩm. Thử thêm tên sản phẩm vào danh sách rồi phân tích lại.</p>}
      </Section>
      <Section title={`Sản phẩm tìm thấy (${products.length})`}>
        <ul className="divide-y divide-line">{all.map((x) => <ProductRow key={x.id} x={x} p={p} others={products.filter((o) => o.id !== x.id)} />)}</ul>
      </Section>
      <Transcript p={p} />
      {open && <SegmentDialog seg={open} p={p} products={products} onClose={() => setSeg(null)} />}
    </>
  );
}

function ProductRow({ x, p, others }: { x: Product; p: ProjectDetail; others: Product[] }) {
  const keys = [["products", p.id], ["segments", p.id], ["clips", p.id], ["projects"], ["project", p.id]];
  const save = useAct((b: Partial<Product>) => patch(`/api/products/${x.id}`, b), { refresh: keys });
  const merge = useAct((into: string) => post(`/api/products/${x.id}/merge`, { into }), { ok: "Đã gộp sản phẩm.", refresh: keys });
  const [name, setName] = useState<string | null>(null);
  const [merging, setMerging] = useState(false);
  const [text, tone] = PRODUCT_STATUS[x.status];
  const e = x.evidence;
  return (
    <li className={`flex flex-wrap items-start gap-4 py-3.5 first:pt-0 last:pb-0 ${x.status === "rejected" ? "opacity-55" : ""}`}>
      <Thumb pid={p.id} t={x.thumb_time} className="h-18 w-32 rounded-md" />
      <div className="min-w-0 flex-1 basis-72">
        {name !== null ? (
          <form className="flex max-w-md gap-2" onSubmit={(ev) => { ev.preventDefault(); if (name.trim()) save.mutate({ name }); setName(null); }}>
            <input className="field" autoFocus aria-label="Tên sản phẩm" value={name} onChange={(ev) => setName(ev.target.value)} onKeyDown={(ev) => ev.key === "Escape" && setName(null)} />
            <Button type="submit" variant="primary">Lưu</Button>
          </form>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-semibold">{x.name}</h3>
            <Badge tone={tone}>{text}</Badge>
            {x.source !== "manual" && <span className="text-[13px] text-muted">Tin cậy {Math.round(x.confidence * 100)}%</span>}
          </div>
        )}
        <Meta items={[!!e.total_seconds && length(e.total_seconds), `${x.clips} clip`, !!e.mentions && `${e.mentions} lần nhắc tên`, !!e.modes?.length && `Dựa vào ${e.modes.map((m) => MODES[m] ?? m).join(", ")}`]} />
        {e.quotes?.slice(0, 2).map((q) => <p key={q.t} className="mt-1 text-[13px]"><span className="text-muted tabular-nums">{clock(q.t)}</span> “{q.text}”</p>)}
      </div>
      <div className="flex items-center gap-1">
        {x.status !== "confirmed" && <Button small variant={x.status === "needs_review" ? "primary" : "plain"} icon={Check} onClick={() => save.mutate({ status: "confirmed" })}>{x.status === "rejected" ? "Dùng lại" : "Xác nhận"}</Button>}
        <IconButton icon={Pencil} label={`Đổi tên ${x.name}`} onClick={() => setName(x.name)} />
        {others.length > 0 && <IconButton icon={Merge} label={`Gộp ${x.name} vào sản phẩm khác`} onClick={() => setMerging(true)} />}
        {x.status !== "rejected" && <IconButton icon={X} label={`Bỏ ${x.name}`} onClick={() => save.mutate({ status: "rejected" })} />}
      </div>
      {merging && (
        <Modal title={`Gộp “${x.name}” vào`} onClose={() => setMerging(false)}>
          <p className="mb-3 text-muted">Mọi đoạn và clip chuyển sang sản phẩm được chọn. Tên cũ được nhớ làm tên gọi khác.</p>
          <div className="space-y-2">{others.map((o) => <Button key={o.id} className="w-full justify-start" onClick={() => { merge.mutate(o.id); setMerging(false); }}>{o.name}</Button>)}</div>
        </Modal>
      )}
    </li>
  );
}

function SegmentDialog({ seg, p, products, onClose }: { seg: Segment; p: ProjectDetail; products: Product[]; onClose: () => void }) {
  const keys = [["products", p.id], ["segments", p.id], ["clips", p.id], ["projects"]];
  const save = useAct((product_id: string) => patch(`/api/segments/${seg.id}`, { product_id }), { ok: "Đã lưu sản phẩm cho đoạn này.", refresh: keys, done: onClose });
  const [pick, setPick] = useState(seg.product_id ?? "");
  const player = useRef<PlayerHandle>(null);
  const clip = { id: seg.id, start: seg.start, end: seg.end, crop: { mode: "fit" }, style: { enabled: false } } as Clip;
  const wide = { ...p, effective_settings: { ...p.effective_settings, export: { ...p.effective_settings.export, aspect: "source" as const } } };
  return (
    <Modal wide title={`Đoạn ${clock(seg.start)}–${clock(seg.end)}`} onClose={onClose}
      footer={<Button variant="primary" icon={Check} disabled={!pick} busy={save.isPending} onClick={() => save.mutate(pick)}>{pick === seg.product_id ? "Đúng sản phẩm này" : "Lưu sản phẩm"}</Button>}>
      <div className="grid gap-5 md:grid-cols-[1.4fr_1fr]">
        <ClipPlayer ref={player} clip={clip} project={wide} maxHeight="50vh" />
        <div className="space-y-4">
          <label className="block"><span className="label">Đoạn này đang bán gì?</span>
            <select className="field" value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="" disabled>Chọn sản phẩm</option>
              {products.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          </label>
          <p className="text-muted">Độ tin cậy {Math.round(seg.confidence * 100)}%{seg.evidence.modes?.length ? `, dựa vào ${seg.evidence.modes.map((m) => MODES[m] ?? m).join(", ")}` : ""}.</p>
          {seg.evidence.quotes?.map((q) => (
            <button key={q.t} type="button" className="block w-full text-left hover:text-accent" onClick={() => player.current?.seek(q.t, true)}><span className="text-muted tabular-nums">{clock(q.t)}</span> “{q.text}”</button>
          ))}
        </div>
      </div>
    </Modal>
  );
}

function Transcript({ p }: { p: ProjectDetail }) {
  const { data } = useTranscript(p.id);
  const [q, setQ] = useState("");
  const [view, setView] = useState<"few" | "all">("few");
  if (!data?.sentences.length) return null;
  const hit = q ? data.sentences.filter((s) => s.text.toLocaleLowerCase("vi").includes(q.toLocaleLowerCase("vi"))) : data.sentences;
  const shown = view === "all" ? hit.slice(0, 1500) : hit.slice(0, 12);
  return (
    <Section title={`Lời thoại (${data.sentences.length} câu)`} actions={<>
      <div className="relative"><Search size={15} className="absolute top-2.5 left-2.5 text-muted" aria-hidden /><input className="field w-60 pl-8" aria-label="Tìm trong lời thoại" placeholder="Tìm trong lời thoại" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <Segmented label="Hiển thị" value={view} onChange={setView} options={[["few", "Rút gọn"], ["all", "Tất cả"]]} /></>}>
      <ul className="max-h-[60vh] space-y-1.5 overflow-y-auto">
        {shown.map((s) => <li key={s.i} className="grid grid-cols-[64px_1fr] gap-2"><span className="text-muted tabular-nums">{clock(s.start)}</span><span className={s.conf < 0.5 ? "text-muted italic" : ""}>{s.text}</span></li>)}
        {!hit.length && <li className="text-muted">Không có câu nào chứa “{q}”.</li>}
      </ul>
      {shown.length < hit.length && <p className="mt-3 text-[13px] text-muted">Đang hiện {shown.length} trong {hit.length} câu.</p>}
    </Section>
  );
}
