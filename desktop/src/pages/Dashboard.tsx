import { Film, FolderSearch, Trash2, Upload } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { JobCard, Meta, ModelGate, Thumb } from "../components/shared";
import { Badge, Button, Confirm, Empty, IconButton, Loading, Page, Section, Toggle } from "../components/ui";
import { del } from "../lib/api";
import { length, when } from "../lib/format";
import { isActive, useAct, useJobs, useProjects } from "../lib/queries";
import { useUI } from "../lib/store";
import type { Job, Project } from "../lib/types";

export function Dashboard() {
  const { data: projects, isLoading } = useProjects();
  const { data: jobs = [] } = useJobs();
  const nav = useNavigate();
  const [remove, setRemove] = useState<Project | null>(null);
  const running = jobs.filter((j) => isActive(j) || j.status === "interrupted");
  return (
    <Page title="Tổng quan" note="Thả một buổi livestream vào cửa sổ, ứng dụng sẽ tìm sản phẩm và đề xuất clip cho bạn duyệt."
      actions={<Button variant="primary" icon={Upload} onClick={() => nav("/import")}>Nhập video</Button>}>
      <ModelGate />
      {running.length > 0 && <Section title="Đang xử lý" className="mb-5"><div className="space-y-5">{running.slice(0, 4).map((j) => <JobCard key={j.id} job={j} />)}</div></Section>}
      {isLoading ? <Loading what="dự án" /> : !projects?.length ? (
        <Empty icon={Film} title="Chưa có dự án nào" action={<Button variant="primary" icon={Upload} onClick={() => nav("/import")}>Chọn video</Button>}>
          Kéo file livestream vào đây. Video ở nguyên vị trí cũ trên máy, không bị sao chép hay tải lên mạng.
        </Empty>
      ) : (
        <ul className="grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(310px,1fr))]">
          {projects.map((p) => <ProjectCard key={p.id} p={p} job={jobs.find((j) => j.project_id === p.id && isActive(j))} onRemove={() => setRemove(p)} />)}
        </ul>
      )}
      {remove && <RemoveProject p={remove} onClose={() => setRemove(null)} />}
    </Page>
  );
}

function ProjectCard({ p, job, onRemove }: { p: Project; job?: Job; onRemove: () => void }) {
  const nav = useNavigate();
  const setProject = useUI((s) => s.setProject);
  const go = (to: string) => () => { setProject(p.id); nav(to); };
  const waiting = p.clips - p.approved;
  return (
    <li className="card flex flex-col overflow-hidden">
      <button type="button" onClick={go(p.clips ? "/clips" : "/analysis")} aria-label={`Mở ${p.name}`} className="block w-full">
        <Thumb pid={p.id} t={p.duration * 0.2} className="aspect-video w-full" />
      </button>
      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex items-start justify-between gap-2">
          <h2 className="min-w-0 truncate font-semibold" title={p.name}>{p.name}</h2>
          {!p.source_exists && !job ? <Badge tone="bad">Mất video gốc</Badge> : job ? <Badge tone="info">{Math.round(job.progress * 100)}%</Badge> : !p.clips ? <Badge>Chưa phân tích</Badge> : null}
        </div>
        <Meta items={[p.duration ? length(p.duration) : "Đang tải về", when(p.updated_at)]} />
        {p.clips > 0 && (
          <p>{p.products} sản phẩm, {p.clips} clip. {p.review > 0 ? <span className="text-warn">{p.review} clip cần xác nhận sản phẩm.</span> : waiting > 0 ? `${waiting} clip chờ duyệt.` : "Đã duyệt hết."}</p>
        )}
        <div className="mt-auto flex items-center gap-2 pt-2">
          {p.clips > 0 ? <Button small variant="primary" icon={Film} onClick={go("/clips")}>Duyệt clip</Button> : <Button small icon={FolderSearch} onClick={go("/analysis")}>Mở phân tích</Button>}
          {p.clips > 0 && <Button small variant="ghost" icon={FolderSearch} onClick={go("/analysis")}>Phân tích</Button>}
          <span className="flex-1" />
          <IconButton icon={Trash2} label={`Xóa dự án ${p.name}`} disabled={!!job} onClick={onRemove} />
        </div>
      </div>
    </li>
  );
}

function RemoveProject({ p, onClose }: { p: Project; onClose: () => void }) {
  const [source, setSource] = useState(false);
  const act = useAct(() => del(`/api/projects/${p.id}?delete_source=${source}`), { ok: "Đã xóa dự án.", refresh: [["projects"], ["storage"]], done: onClose });
  return (
    <Confirm danger title={`Xóa dự án “${p.name}”?`} yes={source ? "Xóa dự án và video gốc" : "Xóa dự án"} busy={act.isPending} onYes={() => act.mutate()} onClose={onClose}>
      <p>Kết quả phân tích, danh sách clip và bản xem trước sẽ bị xóa. Các file đã xuất vẫn còn.</p>
      {p.source_exists && (
        <div className="rounded-md bg-raised p-3">
          <Toggle checked={source} onChange={setSource}>Xóa luôn video gốc khỏi máy<span className="block text-[13px] break-all text-muted">{p.source_path}</span></Toggle>
          {source && <p className="mt-2 text-bad">Không thể khôi phục video gốc sau khi xóa.</p>}
        </div>
      )}
    </Confirm>
  );
}
