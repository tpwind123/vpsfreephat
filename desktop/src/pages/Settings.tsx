import { ArchiveRestore, Eraser, FolderInput, Save, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ExportFields } from "../components/shared";
import { Badge, Button, Confirm, Field, Loading, NumberInput, Page, Section, Segmented, Toggle } from "../components/ui";
import { get, post, put } from "../lib/api";
import { bytes, when } from "../lib/format";
import { pickFile, pickFolder } from "../lib/native";
import { client, useAct, useHardware, useJobs, useModels, useSettings, useStorage } from "../lib/queries";
import { notify } from "../lib/store";
import type { Settings as S, StorageInfo } from "../lib/types";
import { StyleFields } from "./Editor";

type Tab = "ai" | "video" | "storage" | "machine";
export function Settings() {
  const { data } = useSettings();
  const [tab, setTab] = useState<Tab>("ai");
  const [draft, setDraft] = useState<S | null>(null);
  useEffect(() => { if (data) setDraft((d) => d ?? data); }, [data]);
  const save = useAct((s: S) => put<S>("/api/settings", s), { ok: "Đã lưu cài đặt.", refresh: [["settings"], ["hardware"], ["project"]], done: (r) => { client.setQueryData(["settings"], r); setDraft(r); } });
  if (!draft || !data) return <Loading what="cài đặt" />;
  const strip = ({ workspace_dir: _w, models_dir: _m, export_dir: _e, ...x }: S) => JSON.stringify(x);
  const dirty = strip(draft) !== strip(data);
  const set = (b: Partial<S>) => setDraft({ ...draft, ...b });
  const an = (b: Partial<S["analysis"]>) => set({ analysis: { ...draft.analysis, ...b } });
  return (
    <Page title="Cài đặt" actions={(tab === "ai" || tab === "video" || dirty) && <>
      {dirty && <Button onClick={() => setDraft(data)}>Bỏ thay đổi</Button>}<Button variant="primary" icon={Save} disabled={!dirty} busy={save.isPending} onClick={() => save.mutate(draft)}>Lưu cài đặt</Button></>}>
      <div className="mb-5"><Segmented<Tab> label="Nhóm cài đặt" value={tab} onChange={setTab} options={[["ai", "Phân tích"], ["video", "Phụ đề và xuất file"], ["storage", "Lưu trữ và sao lưu"], ["machine", "Máy và giao diện"]]} /></div>
      <div className="max-w-5xl space-y-5">
        {tab === "ai" && <Ai s={draft} an={an} set={set} />}
        {tab === "video" && <>
          <Section title="Phụ đề mặc định"><StyleFields style={draft.subtitle} onChange={(b) => set({ subtitle: { ...draft.subtitle, ...b } })} /></Section>
          <Section title="Xuất file mặc định">
            <ExportFields value={draft.export} onChange={(b) => set({ export: { ...draft.export, ...b } })} />
            <Field label="Bộ mã hóa hình" className="mt-4 max-w-md" hint="Tự động sẽ dùng card NVIDIA nếu có, lỗi thì chuyển về CPU.">
              <select className="field" value={draft.export.encoder} onChange={(e) => set({ export: { ...draft.export, encoder: e.target.value as S["export"]["encoder"] } })}><option value="auto">Tự động</option><option value="x264">CPU (x264)</option><option value="nvenc">Card NVIDIA (NVENC)</option></select>
            </Field>
          </Section></>}
        {tab === "storage" && <Storage />}
        {tab === "machine" && <Machine s={draft} set={set} />}
      </div>
    </Page>
  );
}

function Ai({ s, an, set }: { s: S; an: (b: Partial<S["analysis"]>) => void; set: (b: Partial<S>) => void }) {
  const { data: models } = useModels();
  const { data: ollama } = useQuery({ queryKey: ["ollama"], queryFn: () => get<{ running: boolean; models: string[] }>("/api/ollama") });
  const a = s.analysis;
  return (
    <>
      <Section title="Tốc độ và độ chính xác">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Chế độ chạy" hint="Tiết kiệm phù hợp khi vừa phân tích vừa dùng máy làm việc khác.">
            <select className="field" value={s.performance} onChange={(e) => set({ performance: e.target.value as S["performance"] })}><option value="auto">Tự chọn theo máy</option><option value="eco">Tiết kiệm (ít RAM, ít CPU)</option><option value="balanced">Cân bằng</option><option value="quality">Chính xác nhất</option></select>
          </Field>
          <Field label="Model nhận giọng nói">
            <select className="field" value={a.whisper_model} onChange={(e) => an({ whisper_model: e.target.value })}>
              <option value="auto">Tự chọn theo máy</option>
              {models?.models.filter((m) => m.kind === "asr").map((m) => <option key={m.id} value={m.id.replace("whisper-", "")} disabled={!m.installed}>{m.name}{m.installed ? "" : " (chưa cài)"}</option>)}
            </select>
          </Field>
          <Field label="Xử lý bằng"><select className="field" value={s.device} onChange={(e) => set({ device: e.target.value as S["device"] })}><option value="auto">Tự động</option><option value="cpu">Chỉ CPU</option><option value="cuda">Card NVIDIA</option></select></Field>
          <Field label="Lấy một khung hình mỗi (giây)" hint="Nhỏ hơn thì kỹ hơn nhưng lâu hơn."><NumberInput value={a.frame_interval} min={0.5} max={10} step={0.5} onCommit={(v) => an({ frame_interval: v })} /></Field>
        </div>
      </Section>
      <Section title="Clip đề xuất">
        <div className="grid gap-4 sm:grid-cols-4">
          <Field label="Ngắn nhất (giây)"><NumberInput value={a.clip_min} min={5} max={300} onCommit={(v) => an({ clip_min: v })} /></Field>
          <Field label="Lý tưởng (giây)"><NumberInput value={a.clip_target} min={5} max={600} onCommit={(v) => an({ clip_target: v })} /></Field>
          <Field label="Dài nhất (giây)"><NumberInput value={a.clip_max} min={8} max={900} onCommit={(v) => an({ clip_max: v })} /></Field>
          <Field label="Clip mỗi sản phẩm"><NumberInput value={a.clips_per_product} min={1} max={30} onCommit={(v) => an({ clips_per_product: v })} /></Field>
        </div>
        <Field label={`Hỏi lại khi độ tin cậy dưới ${Math.round(a.review_threshold * 100)}%`} className="mt-4 max-w-md" hint="Tăng lên nếu muốn tự kiểm tra nhiều hơn."><input type="range" className="w-full accent-(--accent)" min={0.3} max={0.95} step={0.05} value={a.review_threshold} onChange={(e) => an({ review_threshold: Number(e.target.value) })} /></Field>
      </Section>
      <Section title="Ollama (không bắt buộc)" actions={ollama && <Badge tone={ollama.running ? "ok" : "muted"}>{ollama.running ? "Đang chạy" : "Không tìm thấy"}</Badge>}>
        <div className="space-y-4">
          <Toggle checked={a.use_ollama} disabled={!ollama?.running && !a.use_ollama} onChange={(v) => an({ use_ollama: v })}>Dùng Ollama trên máy để gợi ý thêm tên sản phẩm</Toggle>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Địa chỉ"><input className="field" value={s.ollama_url} onChange={(e) => set({ ollama_url: e.target.value })} /></Field>
            <Field label="Model"><select className="field" value={s.ollama_model} onChange={(e) => set({ ollama_model: e.target.value })}><option value="">Chưa chọn</option>{[...new Set([...(ollama?.models ?? []), ...(s.ollama_model ? [s.ollama_model] : [])])].map((m) => <option key={m}>{m}</option>)}</select></Field>
          </div>
        </div>
      </Section>
    </>
  );
}

const PLACES: [keyof StorageInfo["locations"], string][] = [["workspace", "Dữ liệu dự án"], ["models", "Model AI"], ["exports", "Video đã xuất"]];
function Storage() {
  const { data: st } = useStorage();
  const { data: jobs = [] } = useJobs();
  const { data: backups = [] } = useQuery({ queryKey: ["backups"], queryFn: () => get<{ name: string; path: string; size: number; mtime: number }[]>("/api/backups") });
  const [move, setMove] = useState<{ which: string; name: string; target: string } | null>(null);
  const [restore, setRestore] = useState<{ name: string; path: string } | null>(null);
  const doMove = useAct((b: { which: string; target: string }) => post("/api/storage/move", b), { ok: "Đang chuyển, theo dõi trong Tác vụ.", refresh: [["jobs"]], done: () => setMove(null) });
  const clean = useAct((b: object) => post<{ freed: number }>("/api/storage/cleanup", b), { refresh: [["storage"]], done: (r) => notify(`Đã giải phóng ${bytes(r.freed)}.`) });
  const backup = useAct(() => post("/api/backups"), { ok: "Đã sao lưu.", refresh: [["backups"]] });
  const doRestore = useAct((path: string) => post("/api/backups/restore", { path }), { ok: "Đã khôi phục.", done: () => { setRestore(null); void client.invalidateQueries(); } });
  const check = useAct(() => post("/api/storage/integrity"), { refresh: [["jobs"]] });
  if (!st) return <Loading what="thông tin ổ đĩa" />;
  const integrity = jobs.find((j) => j.kind === "integrity" && j.status === "done");
  const temp = st.projects.reduce((a, p) => a + p.temp, 0) + st.orphans.size;
  return (
    <>
      <Section title="Vị trí lưu">
        <ul className="divide-y divide-line">
          {PLACES.map(([k, name]) => (
            <li key={k} className="flex flex-wrap items-center gap-4 py-3 first:pt-0 last:pb-0">
              <div className="min-w-0 flex-1 basis-80"><p className="font-medium">{name}</p><p className="break-all text-muted">{st.locations[k].path}</p></div>
              <p className="text-right text-[13px] text-muted tabular-nums">Đang dùng {bytes(st.locations[k].size)}<br />Ổ còn trống {bytes(st.locations[k].free)}</p>
              <Button small icon={FolderInput} onClick={async () => { const t = await pickFolder(); if (t) setMove({ which: k, name, target: t }); }}>Chuyển</Button>
            </li>
          ))}
        </ul>
      </Section>
      <Section title="Dung lượng theo dự án" actions={<Button small icon={Eraser} disabled={!temp} busy={clean.isPending} onClick={() => clean.mutate({ orphans: true })}>Dọn {bytes(temp)} dữ liệu tạm</Button>}>
        <p className="mb-3 text-muted">Dữ liệu tạm gồm âm thanh trích ra, bản xem trước và khung hình thừa. Video gốc, clip và file xuất không bị đụng tới.</p>
        {!st.projects.length ? <p className="text-muted">Chưa có dự án nào.</p> : <table className="w-full table-fixed"><thead><tr className="text-left text-[13px] text-muted"><th className="pb-1.5 font-medium">Dự án</th><th className="w-32 pb-1.5 font-medium">Tổng</th><th className="w-32 pb-1.5 font-medium">Tạm</th></tr></thead>
          <tbody className="divide-y divide-line">{st.projects.map((p) => <tr key={p.id}><td className="truncate py-1.5 pr-3">{p.name}</td><td className="tabular-nums">{bytes(p.total)}</td><td className="text-muted tabular-nums">{bytes(p.temp)}</td></tr>)}</tbody></table>}
      </Section>
      <Section title="Sao lưu cơ sở dữ liệu" actions={<><Button small icon={ArchiveRestore} onClick={async () => { const f = await pickFile(["db"]); if (f) setRestore({ name: f, path: f }); }}>Khôi phục từ tệp</Button><Button small icon={Save} busy={backup.isPending} onClick={() => backup.mutate()}>Sao lưu ngay</Button></>}>
        <p className="mb-3 text-muted">Bản sao lưu chứa dự án, sản phẩm, clip và chỉnh sửa. Video không nằm trong bản sao lưu.</p>
        <ul className="divide-y divide-line">{backups.slice(0, 10).map((b) => <li key={b.path} className="flex items-center gap-3 py-1.5"><span className="min-w-0 flex-1 truncate">{b.name}</span><span className="text-[13px] text-muted tabular-nums">{when(new Date(b.mtime * 1000).toISOString())} · {bytes(b.size)}</span><Button small variant="ghost" onClick={() => setRestore(b)}>Khôi phục</Button></li>)}{!backups.length && <li className="text-muted">Chưa có bản sao lưu nào.</li>}</ul>
      </Section>
      <Section title="Kiểm tra toàn vẹn dữ liệu" actions={<Button small icon={ShieldCheck} busy={check.isPending} onClick={() => check.mutate()}>Kiểm tra</Button>}>
        {!integrity ? <p className="text-muted">Đối chiếu video gốc, kết quả phân tích và file đã xuất với những gì đã lưu.</p>
          : integrity.result.issues.length ? <ul className="list-disc space-y-1 pl-5">{integrity.result.issues.map((x: { text: string }, i: number) => <li key={i}>{x.text}</li>)}</ul>
            : <p className="text-ok">Không phát hiện vấn đề nào trong {integrity.result.checked} mục ({when(integrity.finished_at!)}).</p>}
      </Section>
      {move && <Confirm title={`Chuyển ${move.name.toLowerCase()}?`} yes="Chuyển" busy={doMove.isPending} onYes={() => doMove.mutate(move)} onClose={() => setMove(null)}>
        <p>Chuyển {bytes(st.locations[move.which as "models"].size)} tới:</p><p className="break-all font-medium">{move.target}</p><p className="text-muted">Dữ liệu cũ chỉ bị xóa sau khi bản mới được chép và đối chiếu xong.</p></Confirm>}
      {restore && <Confirm danger title="Khôi phục từ bản sao lưu?" yes="Khôi phục" busy={doRestore.isPending} onYes={() => doRestore.mutate(restore.path)} onClose={() => setRestore(null)}>
        <p className="break-all">{restore.name}</p><p>Dữ liệu hiện tại sẽ được thay bằng bản này. Ứng dụng tự lưu một bản của dữ liệu hiện tại trước khi thay.</p></Confirm>}
    </>
  );
}

function Machine({ s, set }: { s: S; set: (b: Partial<S>) => void }) {
  const { data: h } = useHardware();
  return (
    <>
      <Section title="Giao diện"><Segmented label="Màu giao diện" value={s.theme} onChange={(theme) => set({ theme })} options={[["dark", "Tối"], ["light", "Sáng"], ["system", "Theo Windows"]]} /></Section>
      <Section title="Cấu hình máy">
        {!h ? <Loading what="cấu hình máy" /> : <>
          <dl className="grid grid-cols-[160px_1fr] gap-x-4 gap-y-2">
            <dt className="text-muted">CPU</dt><dd>{h.cpu.name} ({h.cpu.cores} nhân, {h.cpu.threads} luồng)</dd>
            <dt className="text-muted">RAM</dt><dd>{bytes(h.ram.total)}, còn trống {bytes(h.ram.available)}</dd>
            <dt className="text-muted">Card đồ họa</dt><dd>{h.gpus.length ? h.gpus.map((g) => `${g.name} (${bytes(g.vram)})`).join(", ") : "Không có card NVIDIA"}</dd>
            <dt className="text-muted">CUDA</dt><dd>{h.cuda.available ? "Dùng được" : h.cuda.reason || "Không dùng được, sẽ chạy bằng CPU"}</dd>
            <dt className="text-muted">Xuất bằng NVENC</dt><dd>{h.nvenc ? "Dùng được" : "Không, sẽ xuất bằng CPU"}</dd>
            <dt className="text-muted">Hệ điều hành</dt><dd>{h.os}</dd>
          </dl>
          <p className="mt-4 rounded-md bg-raised p-3">Đang dùng: model giọng nói {h.profile.whisper_model} trên {h.profile.device === "cuda" ? "card NVIDIA" : "CPU"}. {h.profile.reason}</p>
        </>}
      </Section>
    </>
  );
}
