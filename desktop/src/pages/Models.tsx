import { Download, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { useState } from "react";
import { InstallModel, JobActions } from "../components/shared";
import { Badge, Button, Confirm, IconButton, Loading, Page, Progress, Section } from "../components/ui";
import { del, post } from "../lib/api";
import { bytes, eta } from "../lib/format";
import { isActive, useAct, useHardware, useJobs, useModels } from "../lib/queries";
import type { ModelInfo } from "../lib/types";

const KINDS: [string, string][] = [["asr", "Nhận giọng nói (bắt buộc có ít nhất một)"], ["object", "Nhận diện vật thể"], ["embedding", "Hiểu hình ảnh sản phẩm"], ["ocr", "Đọc chữ trên màn hình"], ["face", "Tìm khuôn mặt"], ["runtime", "Tăng tốc bằng card NVIDIA"]];
const COMPAT = { ok: ["Hợp với máy này", "ok"], slow: ["Chạy chậm", "warn"], no: ["Máy không đủ", "bad"] } as const;

export function Models() {
  const { data, isLoading } = useModels();
  const { data: hw } = useHardware();
  const [install, setInstall] = useState<ModelInfo | null>(null);
  const [remove, setRemove] = useState<ModelInfo | null>(null);
  const drop = useAct((id: string) => del(`/api/models/${id}`), { ok: "Đã gỡ model.", refresh: [["models"], ["hardware"], ["storage"]], done: () => setRemove(null) });
  if (isLoading || !data) return <Loading what="danh sách model" />;
  return (
    <Page title="Model AI" note={<>Model chạy hoàn toàn trên máy bạn, lưu tại <span className="break-all text-ink">{data.dir}</span>. Đổi nơi lưu trong Cài đặt.</>}>
      <div className="space-y-5">
        {KINDS.map(([kind, title]) => {
          const list = data.models.filter((m) => m.kind === kind);
          return list.length ? <Section key={kind} title={title}><ul className="divide-y divide-line">{list.map((m) => <Row key={m.id} m={m} best={hw?.recommended_model === m.id} onInstall={() => setInstall(m)} onRemove={() => setRemove(m)} />)}</ul></Section> : null;
        })}
      </div>
      {install && <InstallModel model={install} onClose={() => setInstall(null)} />}
      {remove && <Confirm danger title={`Gỡ ${remove.name}?`} yes="Gỡ model" busy={drop.isPending} onYes={() => drop.mutate(remove.id)} onClose={() => setRemove(null)}><p>Giải phóng {bytes(remove.size)}. Muốn dùng lại phải tải lại từ Internet.</p></Confirm>}
    </Page>
  );
}
function Row({ m, best, onInstall, onRemove }: { m: ModelInfo; best: boolean; onInstall: () => void; onRemove: () => void }) {
  const { data: jobs = [] } = useJobs();
  const job = jobs.find((j) => j.kind === "model_install" && j.payload.model_id === m.id && (isActive(j) || ["error", "interrupted"].includes(j.status)));
  const live = job && (!m.installed || isActive(job)) ? job : undefined;
  const verify = useAct(() => post(`/api/models/${m.id}/verify`), { refresh: [["jobs"]] });
  const [text, tone] = COMPAT[m.compat.level];
  return (
    <li className="py-3.5 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-96">
          <div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold">{m.name}</h3>{m.installed && <Badge tone="ok">{m.bundled ? "Có sẵn" : "Đã cài"}</Badge>}{best && <Badge tone="info">Nên dùng</Badge>}{!m.installed && <Badge tone={tone}>{text}</Badge>}{m.update_available && <Badge tone="warn">Có bản mới</Badge>}</div>
          <p className="text-muted">{m.description}</p>
          <p className="text-[13px] text-muted">{bytes(m.size)} · Phiên bản {m.version} · {m.license}{m.compat.level !== "ok" && !m.installed ? ` · ${m.compat.text}` : ""}</p>
        </div>
        {live ? <JobActions job={live} /> : (
          <div className="flex items-center gap-1">
            {m.installed && <Button small variant="ghost" icon={ShieldCheck} busy={verify.isPending} onClick={() => verify.mutate()}>Kiểm tra file</Button>}
            {m.update_available && <Button small icon={RefreshCw} onClick={onInstall}>Cập nhật</Button>}
            {!m.installed && <Button small variant={best ? "primary" : "plain"} icon={Download} disabled={m.compat.level === "no"} onClick={onInstall}>Tải {bytes(m.size)}</Button>}
            {m.installed && !m.bundled && <IconButton icon={Trash2} label={`Gỡ ${m.name}`} onClick={onRemove} />}
          </div>
        )}
      </div>
      {live && <div className="mt-2"><Progress value={live.progress} label={`Tải ${m.name}`} tone={live.status === "error" ? "bad" : "accent"} /><p className={`mt-1 text-[13px] ${live.status === "error" ? "text-bad" : "text-muted"}`}>{live.status === "error" ? `${live.error} ${live.hint}` : `${live.message} ${eta(live.started_at, live.progress)}`}</p></div>}
    </li>
  );
}
