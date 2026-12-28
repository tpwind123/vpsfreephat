import { AlignHorizontalJustifyCenter, ArrowLeft, Check, Download, Eye, Maximize, MoveHorizontal, Plus, RotateCcw, ScanFace, Scissors, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ClipPlayer, type PlayerHandle } from "../components/ClipPlayer";
import { ExportDialog, useCurrentProject } from "../components/shared";
import { Badge, Button, Empty, Field, IconButton, Loading, Modal, Page, Progress, Section, Segmented, Toggle } from "../components/ui";
import { get, media, patch, post } from "../lib/api";
import { clock, parseClock } from "../lib/format";
import { CLIP_STATUS } from "../lib/labels";
import { useAct, useClip, useClips, useJobs, useProducts, useProject } from "../lib/queries";
import { notify, useUI } from "../lib/store";
import type { Clip, CropMode, Cue, SubtitleStyle } from "../lib/types";

export function Editor() {
  const { id } = useParams();
  const nav = useNavigate();
  const { id: pid } = useCurrentProject();
  const { data: clips } = useClips(pid);
  const first = clips?.find((c) => c.status !== "rejected");
  useEffect(() => { if (!id && first) nav(`/editor/${first.id}`, { replace: true }); }, [id, first, nav]);
  const { data: clip, error } = useClip(id);
  if (!id || error) return (
    <Page title="Chỉnh sửa clip"><Empty icon={Scissors} title={error ? "Clip này không còn" : "Chưa có clip để chỉnh sửa"} action={<Button variant="primary" onClick={() => nav("/clips")}>Mở thư viện clip</Button>} /></Page>
  );
  return clip ? <Edit key={clip.id} clip={clip} /> : <Loading what="clip" />;
}

type Tab = "trim" | "subs" | "frame" | "info";
function Edit({ clip }: { clip: Clip }) {
  const nav = useNavigate();
  const setProject = useUI((s) => s.setProject);
  useEffect(() => setProject(clip.project_id), [clip.project_id, setProject]);
  const { data: p } = useProject(clip.project_id);
  const player = useRef<PlayerHandle>(null);
  const [tab, setTab] = useState<Tab>("trim");
  const [now, setNow] = useState(clip.start);
  const [draft, setDraft] = useState<Partial<Clip>>({});
  const [exporting, setExporting] = useState(false);
  const save = useAct((b: object) => patch<Clip>(`/api/clips/${clip.id}`, b), { refresh: [["clip", clip.id], ["clips", clip.project_id], ["words", clip.id], ["projects"]], done: () => setDraft({}) });
  const onTime = useCallback((t: number) => setNow(t), []);
  if (!p) return <Loading what="dự án" />;
  const live = { ...clip, ...draft };
  const [text, tone] = CLIP_STATUS[clip.status];
  const seek = (t: number, play?: boolean) => { player.current?.seek(t, play); setNow(t); };
  return (
    <Page title={clip.title} note={<span className="flex items-center gap-2"><Badge tone={tone}>{text}</Badge>{save.isPending ? "Đang lưu…" : "Mọi thay đổi được lưu ngay"}</span>}
      actions={<>
        <Button variant="ghost" icon={ArrowLeft} onClick={() => nav("/clips")}>Thư viện clip</Button>
        {clip.status !== "approved" && <Button icon={Check} onClick={() => save.mutate({ status: "approved" })}>Duyệt</Button>}
        <Button variant="primary" icon={Download} onClick={() => setExporting(true)}>Xuất clip</Button></>}>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(280px,380px)_1fr]">
        <div className="lg:sticky lg:top-6">
          <ClipPlayer ref={player} clip={live} project={p} onTime={onTime} maxHeight="66vh" />
          <Preview clip={clip} />
        </div>
        <div className="min-w-0 space-y-4">
          <Segmented<Tab> label="Phần chỉnh sửa" value={tab} onChange={setTab} options={[["trim", "Cắt theo lời nói"], ["subs", "Phụ đề"], ["frame", "Khung hình"], ["info", "Thông tin"]]} />
          {tab === "trim" && <Trim clip={clip} max={p.duration} now={now} seek={seek} busy={save.isPending} save={save.mutate} />}
          {tab === "subs" && <Subs clip={clip} base={p.effective_settings.subtitle} now={now} seek={seek} save={save.mutate} onDraft={setDraft} />}
          {tab === "frame" && <Frame clip={live} aspect={p.effective_settings.export.aspect} save={save.mutate} onDraft={setDraft} />}
          {tab === "info" && <Info clip={clip} save={save.mutate} />}
        </div>
      </div>
      {exporting && <ExportDialog clips={[clip]} onClose={() => setExporting(false)} />}
    </Page>
  );
}

function Preview({ clip }: { clip: Clip }) {
  const { data: jobs = [] } = useJobs();
  const [job, setJob] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const make = useAct(() => post<{ job_id: string }>(`/api/clips/${clip.id}/preview`), { refresh: [["jobs"]], done: (r) => setJob(r.job_id) });
  const j = jobs.find((x) => x.id === job);
  useEffect(() => {
    if (!j || !["done", "error", "cancelled"].includes(j.status)) return;
    if (j.status === "done") setOpen(true);
    setJob(null);
  }, [j]);
  return (
    <div className="mt-3 text-center">
      {job ? <div className="space-y-1.5"><Progress value={j?.progress ?? 0} label="Dựng bản xem trước" /><p className="text-[13px] text-muted">{j?.message || "Đang chờ dựng"}</p></div>
        : <Button small icon={Eye} busy={make.isPending} onClick={() => make.mutate()}>Xem đúng như file xuất</Button>}
      {open && <Modal title="Bản xem trước" onClose={() => setOpen(false)}><video src={media(`preview/${clip.id}`, { v: Date.now() })} controls autoPlay className="mx-auto max-h-[72vh] rounded-md bg-black" /></Modal>}
    </div>
  );
}

function Trim({ clip, max, now, seek, busy, save }: { clip: Clip; max: number; now: number; seek: (t: number, play?: boolean) => void; busy: boolean; save: (b: object) => void }) {
  const [words, setWords] = useState<[number, number, string][] | null>(null);
  const [pad, setPad] = useState(20);
  const [pick, setPick] = useState<number | null>(null);
  useEffect(() => { get<[number, number, string][]>(`/api/clips/${clip.id}/words?pad=${pad}`).then(setWords, () => setWords([])); }, [clip.id, clip.start, clip.end, pad]);
  const cut = (b: { start?: number; end?: number }) => { save({ ...b, snap: true }); setPick(null); };
  const w = pick !== null ? words?.[pick] : undefined;
  return (
    <Section title="Bấm vào một từ để chọn điểm cắt" actions={<Button small variant="ghost" onClick={() => setPad(pad + 40)}>Xem thêm lời trước và sau</Button>}>
      <div className="mb-3 flex min-h-9 flex-wrap items-center gap-2" aria-live="polite">
        {w ? <>
          <span>Từ “{w[2].trim()}” lúc {clock(w[0], true)}:</span>
          <Button small icon={Scissors} disabled={busy || w[0] >= clip.end - 1} onClick={() => cut({ start: w[0] })}>Bắt đầu clip từ đây</Button>
          <Button small icon={Scissors} disabled={busy || w[1] <= clip.start + 1} onClick={() => cut({ end: w[1] })}>Kết thúc clip ở đây</Button>
        </> : <span className="text-muted">Phần sáng là lời trong clip. Điểm cắt luôn nằm giữa hai từ nên không mất tiếng.</span>}
      </div>
      <div className="max-h-[42vh] overflow-y-auto rounded-md border border-line bg-bg p-4 leading-8">
        {words === null ? <span className="text-muted">Đang tải lời thoại…</span> : !words.length ? <span className="text-muted">Đoạn này không có lời nói. Dùng mốc thời gian bên dưới.</span>
          : words.map((x, i) => {
            const inside = (x[0] + x[1]) / 2 >= clip.start && (x[0] + x[1]) / 2 <= clip.end;
            const on = now >= x[0] && now < x[1];
            return <button key={`${x[0]}-${i}`} type="button" onClick={() => { setPick(i); if (inside) seek(x[0]); }}
              className={`rounded px-0.5 ${i === pick ? "bg-accent text-accent-ink" : on && inside ? "bg-accent-soft text-ink" : inside ? "text-ink hover:bg-raised" : "text-muted/60 hover:bg-raised"}`}>{x[2].trim()} </button>;
          })}
      </div>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <Edge label="Bắt đầu" value={clip.start} busy={busy} onSet={(v) => cut({ start: Math.max(0, Math.min(v, clip.end - 1)) })} />
        <Edge label="Kết thúc" value={clip.end} busy={busy} onSet={(v) => cut({ end: Math.min(max, Math.max(v, clip.start + 1)) })} />
      </div>
      <p className="mt-3 text-[13px] text-muted">Độ dài hiện tại: {clock(clip.end - clip.start, true)}</p>
    </Section>
  );
}
function Edge({ label, value, busy, onSet }: { label: string; value: number; busy: boolean; onSet: (v: number) => void }) {
  const [text, setText] = useState(clock(value, true));
  useEffect(() => setText(clock(value, true)), [value]);
  const commit = () => { const v = parseClock(text); if (v === null) { setText(clock(value, true)); notify("Nhập thời gian dạng phút:giây, ví dụ 12:30,5", "bad"); } else if (Math.abs(v - value) > 0.06) onSet(v); };
  return (
    <div>
      <span className="label">{label}</span>
      <div className="flex gap-1.5">
        {[-1, -0.2].map((d) => <Button key={d} small className="h-9" disabled={busy} aria-label={`${label}: lùi ${-d} giây`} onClick={() => onSet(value + d)}>−{String(-d).replace(".", ",")}s</Button>)}
        <input className="field min-w-0 text-center tabular-nums" aria-label={label} value={text} onChange={(e) => setText(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === "Enter" && commit()} />
        {[0.2, 1].map((d) => <Button key={d} small className="h-9" disabled={busy} aria-label={`${label}: tiến ${d} giây`} onClick={() => onSet(value + d)}>+{String(d).replace(".", ",")}s</Button>)}
      </div>
    </div>
  );
}

function Subs({ clip, base, now, seek, save, onDraft }: { clip: Clip; base: SubtitleStyle; now: number; seek: (t: number, play?: boolean) => void; save: (b: object) => void; onDraft: (d: Partial<Clip>) => void }) {
  const cues = useMemo(() => clip.cues ?? [], [clip.cues]);
  const style = { ...base, ...clip.style };
  const rel = now - clip.start;
  const put = (next: Cue[]) => save({ cues: next });
  const restyle = (b: Partial<SubtitleStyle>, commit = true) => { const s = { ...clip.style, ...b }; if (commit) save({ style: s }); else onDraft({ style: s }); };
  const add = () => {
    const at = Math.max(0, Math.min(rel, clip.end - clip.start - 1.5));
    const next = cues.find((c) => c.start > at);
    if (cues.some((c) => at >= c.start && at < c.end)) return notify("Chỗ này đã có phụ đề. Tua tới đoạn trống rồi thêm.", "info");
    put([...cues, { start: at, end: Math.min(at + 1.5, next?.start ?? clip.end - clip.start), text: "Phụ đề mới" }]);
  };
  return (
    <>
      <Section title="Nội dung phụ đề" actions={<><Button small icon={Plus} onClick={add}>Thêm tại vị trí đang phát</Button>{clip.cues_edited && <Button small variant="ghost" icon={RotateCcw} onClick={() => save({ reset_cues: true })}>Lấy lại bản tự động</Button>}</>}>
        <ul className="max-h-[46vh] space-y-1.5 overflow-y-auto">
          {cues.map((c, i) => (
            <li key={`${c.start}-${i}`} className={`flex items-start gap-2 rounded-md p-1 ${rel >= c.start && rel < c.end ? "bg-accent-soft" : ""}`}>
              <button type="button" className="h-8 w-14 shrink-0 text-left text-[13px] text-muted tabular-nums hover:text-ink" title="Phát từ đây" onClick={() => seek(clip.start + c.start + 0.01, true)}>{clock(c.start, true)}</button>
              <CueText value={c.text} label={`Phụ đề ${i + 1}`} onCommit={(text) => put(cues.map((x, k) => (k === i ? { ...x, text } : x)))} />
              <IconButton icon={Trash2} label={`Xóa phụ đề ${i + 1}`} onClick={() => put(cues.filter((_, k) => k !== i))} />
            </li>
          ))}
          {!cues.length && <li className="text-muted">Clip này không có phụ đề.</li>}
        </ul>
      </Section>
      <Section title="Kiểu chữ của clip này" actions={Object.keys(clip.style).length > 0 && <Button small variant="ghost" icon={RotateCcw} onClick={() => save({ style: {} })}>Dùng kiểu mặc định</Button>}>
        <StyleFields style={style} onChange={restyle} />
      </Section>
    </>
  );
}
function CueText({ value, label, onCommit }: { value: string; label: string; onCommit: (v: string) => void }) {
  const [t, setT] = useState(value);
  useEffect(() => setT(value), [value]);
  return <textarea className="field resize-none py-1" rows={Math.max(1, t.split("\n").length)} aria-label={label} value={t} onChange={(e) => setT(e.target.value)} onBlur={() => t.trim() && t !== value ? onCommit(t) : setT(value)} />;
}
export function StyleFields({ style, onChange }: { style: SubtitleStyle; onChange: (b: Partial<SubtitleStyle>, commit?: boolean) => void }) {
  const range = (k: "size" | "margin_v" | "outline", label: string, min: number, max: number, step = 1) => (
    <Field label={label}>
      <input type="range" className="w-full accent-(--accent)" min={min} max={max} step={step} value={style[k]} onChange={(e) => onChange({ [k]: Number(e.target.value) }, false)}
        onPointerUp={(e) => onChange({ [k]: Number(e.currentTarget.value) })} onKeyUp={(e) => onChange({ [k]: Number(e.currentTarget.value) })} />
    </Field>
  );
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {range("size", "Cỡ chữ", 40, 150)}
      {range("margin_v", "Độ cao so với đáy", 60, 1500, 10)}
      {range("outline", "Độ dày viền chữ", 0, 12)}
      <div className="flex gap-6">
        {([["color", "Màu chữ"], ["outline_color", "Màu viền"]] as const).map(([k, l]) => (
          <Field key={k} label={l}><input type="color" className="h-9 w-16 cursor-pointer rounded border border-line bg-bg" value={style[k]} onChange={(e) => onChange({ [k]: e.target.value }, false)} onBlur={(e) => onChange({ [k]: e.target.value.toUpperCase() })} /></Field>
        ))}
      </div>
      <Toggle checked={style.enabled} onChange={(v) => onChange({ enabled: v })}>Hiện phụ đề trên hình</Toggle>
      <Toggle checked={style.uppercase} onChange={(v) => onChange({ uppercase: v })}>Viết hoa toàn bộ</Toggle>
    </div>
  );
}

const MODES: [CropMode, string, string, typeof ScanFace][] = [
  ["auto", "Theo người nói", "Khung tự dời theo người và sản phẩm.", ScanFace],
  ["center", "Chính giữa", "Khung đứng yên ở giữa hình.", AlignHorizontalJustifyCenter],
  ["manual", "Tự đặt", "Kéo thanh trượt để chọn vị trí.", MoveHorizontal],
  ["fit", "Giữ toàn cảnh", "Thấy hết hình, nền mờ phía sau.", Maximize],
];
function Frame({ clip, aspect, save, onDraft }: { clip: Clip; aspect: string; save: (b: object) => void; onDraft: (d: Partial<Clip>) => void }) {
  const mode = clip.crop.mode ?? "auto";
  const x = clip.crop.x ?? 0.5;
  if (aspect === "source") return <Section title="Khung hình"><p className="text-muted">Dự án đang xuất theo tỉ lệ gốc nên không cắt khung. Đổi tỉ lệ trong Cài đặt nếu cần video dọc.</p></Section>;
  return (
    <Section title={`Cách lấy khung ${aspect}`}>
      <div role="radiogroup" aria-label="Cách lấy khung" className="grid gap-3 sm:grid-cols-2">
        {MODES.map(([m, t, d, Icon]) => (
          <button key={m} type="button" role="radio" aria-checked={m === mode} onClick={() => save({ crop: { mode: m, x } })}
            className={`flex items-start gap-3 rounded-md border p-3 text-left ${m === mode ? "border-accent bg-accent-soft" : "border-line hover:border-muted"}`}>
            <Icon size={20} className={m === mode ? "text-accent" : "text-muted"} aria-hidden /><span><span className="block font-medium">{t}</span><span className="text-[13px] text-muted">{d}</span></span>
          </button>
        ))}
      </div>
      {mode === "manual" && (
        <Field label="Vị trí khung, từ trái sang phải" className="mt-4">
          <input type="range" className="w-full accent-(--accent)" min={0} max={1} step={0.01} value={x} onChange={(e) => onDraft({ crop: { ...clip.crop, x: Number(e.target.value) } })}
            onPointerUp={(e) => save({ crop: { mode, x: Number(e.currentTarget.value) } })} onKeyUp={(e) => save({ crop: { mode, x: Number(e.currentTarget.value) } })} />
        </Field>
      )}
      {mode === "auto" && <p className="mt-3 text-[13px] text-muted">Sau khi đổi điểm cắt, khung tự động được tính lại lúc xem bản dựng hoặc xuất file.</p>}
    </Section>
  );
}

function Info({ clip, save }: { clip: Clip; save: (b: object) => void }) {
  const { data: products = [] } = useProducts(clip.project_id);
  const [title, setTitle] = useState(clip.title);
  const [tags, setTags] = useState(clip.tags.join(", "));
  return (
    <Section title="Thông tin clip">
      <div className="space-y-4">
        <Field label="Tên clip" hint="Dùng làm tên file khi xuất."><input className="field" value={title} onChange={(e) => setTitle(e.target.value)} onBlur={() => title.trim() && title !== clip.title && save({ title: title.trim() })} /></Field>
        <Field label="Sản phẩm">
          <select className="field" value={clip.product_id ?? ""} onChange={(e) => save({ product_id: e.target.value })}>
            <option value="" disabled>Chọn sản phẩm</option>
            {products.filter((x) => x.status !== "rejected").map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </select>
        </Field>
        <Field label="Thẻ, cách nhau bằng dấu phẩy"><input className="field" value={tags} onChange={(e) => setTags(e.target.value)} onBlur={() => tags !== clip.tags.join(", ") && save({ tags: tags.split(",").map((t) => t.trim()).filter(Boolean) })} /></Field>
      </div>
    </Section>
  );
}
