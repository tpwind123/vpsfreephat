import { Ban, Download, FileText, FolderOpen, Pause, Play, RotateCw } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { get, media, post } from "../lib/api";
import { bytes, eta, when } from "../lib/format";
import { JOB_STATUS } from "../lib/labels";
import { pickFolder } from "../lib/native";
import { isActive, useAct, useHardware, useJobs, useModels, useProjects, useSettings } from "../lib/queries";
import { useUI } from "../lib/store";
import type { Clip, ExportRow, Job, ModelInfo, Settings } from "../lib/types";
import { Badge, Button, Confirm, Field, IconButton, Modal, Notice, Progress, Toggle } from "./ui";

export const Thumb = ({ pid, t, className = "", alt = "", center = 0.5 }: { pid: string; t: number; className?: string; alt?: string; center?: number }) => {
  const [bad, setBad] = useState(false);
  // object-position tính theo phần thừa nên phải đổi từ tâm khung sang tỉ lệ này (ảnh ngang, ô 9:16).
  const focus = Math.min(1, Math.max(0, (center - 0.158) / 0.684));
  return bad ? <div className={`bg-raised ${className}`} /> :
    <img src={media(`frame/${pid}`, { t: Math.round(t) })} alt={alt} loading="lazy" onError={() => setBad(true)} style={{ objectPosition: `${focus * 100}% 50%` }} className={`bg-raised object-cover ${className}`} />;
};

/** Dự án đang xem, dùng chung cho các màn Phân tích, Clip, Xuất. */
export function useCurrentProject() {
  const { projectId, setProject } = useUI();
  const { data, isLoading } = useProjects();
  const valid = data?.find((p) => p.id === projectId) ?? data?.[0];
  return { id: valid?.id ?? null, project: valid, projects: data ?? [], loading: isLoading, setProject };
}
export function ProjectPicker() {
  const { id, projects, setProject } = useCurrentProject();
  if (projects.length < 2) return null;
  return (
    <select aria-label="Chọn dự án" className="field !w-60" value={id ?? ""} onChange={(e) => setProject(e.target.value)}>
      {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
    </select>
  );
}

/** Luôn hỏi trước khi tải: nêu rõ dung lượng, nơi lưu và chỗ trống còn lại. */
export function InstallModel({ model, onClose }: { model: ModelInfo; onClose: () => void }) {
  const { data } = useModels();
  const hw = useHardware();
  const free = hw.data?.disks.models?.free;
  const install = useAct(() => post(`/api/models/${model.id}/install`), { ok: "Đã bắt đầu tải. Có thể tiếp tục làm việc khác.", refresh: [["jobs"]], done: onClose });
  const tight = free !== undefined && free < model.size * 1.2;
  return (
    <Confirm title={`Tải ${model.name}?`} yes={`Tải ${bytes(model.size)}`} busy={install.isPending} onYes={() => install.mutate()} onClose={onClose}>
      <p>Cần tải <strong>{bytes(model.size)}</strong> từ Internet một lần duy nhất. Sau đó phần này chạy hoàn toàn trên máy bạn.</p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-muted">Lưu tại</dt><dd className="break-all">{data?.dir}</dd>
        <dt className="text-muted">Ổ đĩa còn trống</dt><dd>{free === undefined ? "…" : bytes(free)}</dd>
        <dt className="text-muted">Trên máy này</dt><dd>{model.compat.text}</dd>
      </dl>
      {tight && <Notice tone="warn" title="Ổ đĩa gần đầy">Hãy dọn bớt, hoặc chuyển nơi lưu model sang ổ khác trong Cài đặt.</Notice>}
    </Confirm>
  );
}
/** Không có model giọng nói thì chưa phân tích được: nói rõ và cho cài ngay tại chỗ. */
export function useSpeechModel() {
  const { data } = useModels();
  const hw = useHardware();
  const all = data?.models.filter((m) => m.kind === "asr" || m.id.startsWith("whisper-")) ?? [];
  return { ready: !data || all.some((m) => m.installed), suggested: all.find((m) => m.id === hw.data?.recommended_model) ?? all.find((m) => m.id === "whisper-small") };
}
export function ModelGate() {
  const { ready, suggested } = useSpeechModel();
  const jobs = useJobs();
  const [ask, setAsk] = useState(false);
  if (ready || !suggested) return null;
  const job = jobs.data?.find((j) => j.kind === "model_install" && String(j.payload.model_id).startsWith("whisper") && isActive(j));
  return (
    <div className="mb-5">
      <Notice tone="warn" title={job ? "Đang tải model nhận giọng nói" : "Cần tải model nhận giọng nói trước khi phân tích"}
        action={!job && <Button variant="primary" icon={Download} onClick={() => setAsk(true)}>Tải {suggested.name} ({bytes(suggested.size)})</Button>}>
        {job ? <><p className="mb-2">{job.message} {eta(job.started_at, job.progress)}</p><Progress value={job.progress} label="Tải model" /></>
          : "Model này đổi lời nói thành chữ, ngay trên máy bạn. Ứng dụng đã chọn bản hợp với cấu hình máy."}
      </Notice>
      {ask && <InstallModel model={suggested} onClose={() => setAsk(false)} />}
    </div>
  );
}

export function JobActions({ job, small = true }: { job: Job; small?: boolean }) {
  const act = useAct((a: string) => post(`/api/jobs/${job.id}/${a}`), { refresh: [["jobs"]] });
  const run = (a: string) => () => act.mutate(a);
  const [log, setLog] = useState(false);
  return (
    <div className="flex items-center gap-1">
      {["running", "queued"].includes(job.status) && <Button small={small} variant="ghost" icon={Pause} disabled={act.isPending} onClick={run("pause")}>Tạm dừng</Button>}
      {["paused", "interrupted"].includes(job.status) && <Button small={small} icon={Play} disabled={act.isPending} onClick={run("resume")}>Tiếp tục</Button>}
      {["error", "cancelled"].includes(job.status) && <Button small={small} icon={RotateCw} disabled={act.isPending} onClick={run("retry")}>Thử lại</Button>}
      {[...["queued", "running", "paused", "interrupted"]].includes(job.status) && <Button small={small} variant="ghost" icon={Ban} disabled={act.isPending} onClick={run("cancel")}>Hủy</Button>}
      <IconButton icon={FileText} label="Xem nhật ký" onClick={() => setLog(true)} />
      {log && <JobLog job={job} onClose={() => setLog(false)} />}
    </div>
  );
}
function JobLog({ job, onClose }: { job: Job; onClose: () => void }) {
  const [text, setText] = useState("Đang tải nhật ký…");
  useEffect(() => {
    get<{ text: string }>(`/api/jobs/${job.id}/log`).then((r) => setText(r.text || "Chưa có dòng nào."), (e: Error) => setText(e.message));
  }, [job.id]);
  return (
    <Modal wide title={`Nhật ký: ${job.title}`} onClose={onClose}>
      <pre className="overflow-x-auto rounded-md bg-bg p-3 font-mono text-xs whitespace-pre-wrap">{text}</pre>
    </Modal>
  );
}
export function JobCard({ job, showProject = true }: { job: Job; showProject?: boolean }) {
  const [text, tone] = JOB_STATUS[job.status];
  const active = isActive(job);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 basis-52 truncate font-medium" title={job.title}>{job.title}</span>
        <Badge tone={tone}>{text}</Badge>
        <JobActions job={job} />
      </div>
      {active && <Progress value={job.progress} label={job.title} tone={job.status === "paused" ? "muted" : "accent"} />}
      <div className="flex flex-wrap justify-between gap-x-4 text-[13px] text-muted">
        <span>{active ? (job.message || (job.status === "queued" ? "Chờ tác vụ trước xong" : "Đang chuẩn bị")) : [showProject && job.project_name, when(job.finished_at ?? job.created_at)].filter(Boolean).join(" · ")}</span>
        {active && <span className="tabular-nums">{Math.round(job.progress * 100)}%{job.status === "running" && eta(job.started_at, job.progress) ? ` · ${eta(job.started_at, job.progress)}` : ""}</span>}
      </div>
      {job.degrade > 0 && active && <p className="text-[13px] text-warn">Máy thiếu bộ nhớ nên đã tự chuyển sang chế độ nhẹ hơn (lần {job.degrade}).</p>}
      {job.status === "error" && <p className="text-[13px] text-bad">{job.error}{job.hint && <span className="block text-muted">{job.hint}</span>}</p>}
    </div>
  );
}

export const ASPECTS: [Settings["export"]["aspect"], string][] = [
  ["9:16", "9:16 dọc (TikTok, Reels, Shorts)"], ["4:5", "4:5 (bài đăng Facebook)"], ["1:1", "1:1 vuông"], ["16:9", "16:9 ngang"], ["source", "Giữ như video gốc"],
];
export function ExportFields({ value, onChange }: { value: Settings["export"]; onChange: (v: Partial<Settings["export"]>) => void }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label="Tỉ lệ khung hình">
        <select className="field" value={value.aspect} onChange={(e) => onChange({ aspect: e.target.value as Settings["export"]["aspect"] })}>
          {ASPECTS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
        </select>
      </Field>
      <Field label="Độ phân giải (cạnh dài)">
        <select className="field" value={value.height} onChange={(e) => onChange({ height: Number(e.target.value) })}>
          {[...new Set([1280, 1920, 2560, 3840, value.height])].sort((a, b) => a - b).map((h) => <option key={h} value={h}>{h} px{h === 1920 ? " (Full HD)" : ""}</option>)}
        </select>
      </Field>
      <Field label="Chất lượng" hint="Chất lượng càng cao, file càng lớn.">
        <select className="field" value={value.crf} onChange={(e) => onChange({ crf: Number(e.target.value) })}>
          {[[17, "Rất cao"], [20, "Cao"], [23, "Vừa"], [27, "File nhỏ"], ...([17, 20, 23, 27].includes(value.crf) ? [] : [[value.crf, `Tùy chỉnh (CRF ${value.crf})`]])].map(([v, t]) => <option key={v} value={v}>{t}</option>)}
        </select>
      </Field>
      <Field label="Khung hình mỗi giây">
        <select className="field" value={value.fps} onChange={(e) => onChange({ fps: Number(e.target.value) })}>
          {[...new Set([24, 25, 30, 60, value.fps])].sort((a, b) => a - b).map((f) => <option key={f}>{f}</option>)}
        </select>
      </Field>
      <div className="space-y-2 sm:col-span-2">
        <Toggle checked={value.burn_subtitles} onChange={(v) => onChange({ burn_subtitles: v })}>Gắn phụ đề vào hình</Toggle>
        <Toggle checked={value.write_srt} onChange={(v) => onChange({ write_srt: v })}>Xuất kèm file phụ đề .srt</Toggle>
        <Toggle checked={value.normalize_audio} onChange={(v) => onChange({ normalize_audio: v })}>Cân âm lượng đều giữa các clip</Toggle>
      </div>
    </div>
  );
}
export function ExportDialog({ clips, onClose }: { clips: Pick<Clip, "id" | "needs_review" | "start" | "end">[]; onClose: () => void }) {
  const nav = useNavigate();
  const { data: st } = useSettings();
  const [over, setOver] = useState<Partial<Settings["export"]>>({});
  const [dir, setDir] = useState<string | null>(null);
  const review = clips.filter((c) => c.needs_review).length;
  const go = useAct(() => post("/api/exports", { clip_ids: clips.map((c) => c.id), settings: over, dir }), { refresh: [["jobs"]], done: () => { onClose(); nav("/exports"); } });
  if (!st) return null;
  return (
    <Modal wide title={`Xuất ${clips.length} clip`} onClose={onClose}
      footer={<><Button onClick={onClose}>Quay lại</Button><Button variant="primary" icon={Download} busy={go.isPending} onClick={() => go.mutate()}>Xuất {clips.length} clip</Button></>}>
      <div className="space-y-5">
        {review > 0 && <Notice tone="warn" title={`${review} clip chưa chắc đúng sản phẩm`}>Bạn vẫn xuất được, nhưng nên xem lại tên sản phẩm của các clip này trước.</Notice>}
        <ExportFields value={{ ...st.export, ...over }} onChange={(v) => setOver({ ...over, ...v })} />
        <div className="flex items-end gap-2">
          <Field label="Thư mục lưu" className="min-w-0 flex-1" hint="Mỗi dự án và mỗi sản phẩm có thư mục con riêng.">
            <input className="field" readOnly value={dir ?? st.export_dir} />
          </Field>
          <Button icon={FolderOpen} className="mb-6.5" onClick={async () => { const d = await pickFolder(dir ?? st.export_dir); if (d) setDir(d); }}>Chọn</Button>
        </div>
      </div>
    </Modal>
  );
}
export const PlayExport = ({ row, onClose }: { row: ExportRow; onClose: () => void }) => (
  <Modal title={row.title} onClose={onClose}>
    <video src={media(`export/${row.id}`)} controls autoPlay className="mx-auto max-h-[70vh] rounded-md bg-black" />
  </Modal>
);
export const Meta = ({ items }: { items: ReactNode[] }) => (
  <p className="flex flex-wrap gap-x-3 text-[13px] text-muted">{items.filter(Boolean).map((x, i) => <span key={i}>{x}</span>)}</p>
);
