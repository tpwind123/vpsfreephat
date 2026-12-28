import { Download, FolderOpen, Play, Trash2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ExportDialog, JobCard, PlayExport, ProjectPicker, useCurrentProject } from "../components/shared";
import { Badge, Button, Confirm, Empty, IconButton, Notice, Page, Section, Toggle } from "../components/ui";
import { del } from "../lib/api";
import { bytes, when } from "../lib/format";
import { openFolder, reveal } from "../lib/native";
import { isActive, useAct, useClips, useExports, useJobs, useSettings } from "../lib/queries";
import { showError } from "../lib/store";
import type { Clip, ExportRow } from "../lib/types";

export function Exports() {
  const nav = useNavigate();
  const { id, project } = useCurrentProject();
  const { data: clips = [] } = useClips(id);
  const { data: rows = [] } = useExports();
  const { data: jobs = [] } = useJobs();
  const { data: st } = useSettings();
  const [play, setPlay] = useState<ExportRow | null>(null);
  const [remove, setRemove] = useState<ExportRow | null>(null);
  const [dialog, setDialog] = useState<Clip[] | null>(null);
  const waiting = clips.filter((c) => c.status === "approved" && !c.exported);
  const active = jobs.filter((j) => j.kind === "export" && (isActive(j) || ["error", "interrupted"].includes(j.status))).slice(0, 5);
  const last = jobs.find((j) => j.kind === "export" && j.status === "done");
  const folder = (path: string) => void reveal(path).catch(showError);
  return (
    <Page title="Xuất video" note={st && <>File lưu tại <span className="break-all text-ink">{st.export_dir}</span></>}
      actions={<><ProjectPicker />{st && <Button icon={FolderOpen} onClick={() => void openFolder(st.export_dir).catch(showError)}>Mở thư mục</Button>}</>}>
      <div className="space-y-5">
        {waiting.length > 0 ? (
          <Notice tone="info" title={`${waiting.length} clip đã duyệt của “${project?.name}” chưa xuất`} action={<Button variant="primary" icon={Download} onClick={() => setDialog(waiting)}>Xuất {waiting.length} clip</Button>} />
        ) : clips.some((c) => c.status === "draft") && !rows.length && (
          <Notice tone="info" title="Chưa có clip nào được duyệt" action={<Button onClick={() => nav("/clips")}>Duyệt clip</Button>}>Duyệt clip trong Thư viện clip rồi quay lại để xuất hàng loạt.</Notice>
        )}
        {active.length > 0 && <Section title="Đang xuất"><div className="space-y-5">{active.map((j) => <JobCard key={j.id} job={j} />)}</div></Section>}
        {!!last?.result?.errors?.length && (
          <Notice tone="warn" title={`Lần xuất gần nhất có ${last.result.errors.length} clip lỗi`}>
            {last.result.errors.map((e: { clip_id: string; error: string }) => <p key={e.clip_id}>{clips.find((c) => c.id === e.clip_id)?.title ?? "Clip"}: {e.error}</p>)}
          </Notice>
        )}
        {!rows.length ? <Empty icon={Download} title="Chưa xuất file nào">File MP4 và phụ đề .srt đã xuất sẽ nằm ở đây.</Empty> : (
          <Section title={`Đã xuất (${rows.length})`}>
            <table className="w-full table-fixed">
              <thead><tr className="text-left text-[13px] text-muted">
                <th className="pb-2 font-medium">Clip</th><th className="w-[24%] pb-2 font-medium">Dự án</th><th className="w-28 pb-2 font-medium">Dung lượng</th><th className="w-32 pb-2 font-medium">Xuất lúc</th><th className="w-28 pb-2"><span className="sr-only">Thao tác</span></th>
              </tr></thead>
              <tbody className="divide-y divide-line">
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2 pr-4"><span className="flex items-center gap-2"><span className="truncate" title={r.path}>{r.title}</span>{!r.exists && <Badge tone="bad">File đã mất</Badge>}</span></td>
                    <td className="truncate pr-4 text-muted">{r.project_name ?? "Dự án đã xóa"}</td>
                    <td className="text-muted tabular-nums">{bytes(r.size)}</td>
                    <td className="text-muted tabular-nums">{when(r.created_at)}</td>
                    <td><span className="flex justify-end">
                      <IconButton icon={Play} label={`Phát ${r.title}`} disabled={!r.exists} onClick={() => setPlay(r)} />
                      <IconButton icon={FolderOpen} label={`Mở thư mục chứa ${r.title}`} disabled={!r.exists} onClick={() => folder(r.path)} />
                      <IconButton icon={Trash2} label={`Xóa ${r.title}`} onClick={() => setRemove(r)} />
                    </span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Section>
        )}
      </div>
      {play && <PlayExport row={play} onClose={() => setPlay(null)} />}
      {remove && <Remove row={remove} onClose={() => setRemove(null)} />}
      {dialog && <ExportDialog clips={dialog} onClose={() => setDialog(null)} />}
    </Page>
  );
}
function Remove({ row, onClose }: { row: ExportRow; onClose: () => void }) {
  const [file, setFile] = useState(false);
  const act = useAct(() => del(`/api/exports/${row.id}?delete_file=${file}`), { ok: "Đã xóa khỏi danh sách.", refresh: [["exports"], ["clips"], ["projects"]], done: onClose });
  return (
    <Confirm danger title="Xóa khỏi danh sách đã xuất?" yes={file ? "Xóa cả file" : "Xóa khỏi danh sách"} busy={act.isPending} onYes={() => act.mutate()} onClose={onClose}>
      <p>{row.title}</p>
      {row.exists && <Toggle checked={file} onChange={setFile}>Xóa luôn file video và phụ đề trên ổ đĩa<span className="block text-[13px] break-all text-muted">{row.path}</span></Toggle>}
    </Confirm>
  );
}
