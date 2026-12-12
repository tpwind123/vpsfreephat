"use client";

import { CheckCircle2, Download, ExternalLink, FileJson, FlaskConical, ShieldCheck, Trash2, XCircle } from "lucide-react";
import { useState } from "react";
import { ErrorBox, Loading, PageHeader } from "@/components/common";
import { JobCard } from "@/components/job-card";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { Job } from "@/lib/types";

type ModelEntry = {
  key: string; name: string; task: string; phase: number; engine: string; description: string;
  license: { code: string; weights: string; commercial_use: string; notes: string; sources: string[]; dependencies: { name: string; license: string }[] };
  commercial_label: string;
  requirements: { min_vram_gb: number; recommended_vram_gb: number; min_ram_gb: number; disk_gb: number; vram_note?: string; cpu_fallback?: string };
  install: { method: string; notes: string; script_windows?: string };
  files: { name: string; dest: string; size_gb: number; url: string }[];
  install_status: { state: string; details: { item: string; ok: boolean }[]; reason?: string; path?: string };
  compatibility: { status: string; reasons: string[] };
  license_gate: { allowed: boolean; needs_ack: boolean; acknowledged: boolean; reason: string };
  last_test: { status: string; message: string; at: string | null };
  download_size_gb: number; verified_in_app: boolean; verification_note?: string;
};
type Plan = { files: { name: string; target: string; size_gb: number; exists: boolean }[]; need_gb: number; free_gb: number; enough_space: boolean;
  compatibility: { status: string; reasons: string[] } };
type Workflow = { key: string; name: string; task: string; task_label: string; source: string; description: string; node_count: number;
  enabled: boolean; required_models: string[]; last_test: { status: string; message: string } };

const TASK_LABEL: Record<string, string> = { virtual_tryon: "Virtual Try-On", image_to_video: "Image-to-Video", face_recognition: "Nhận diện khuôn mặt", tts: "Giọng đọc (TTS)" };
const CU: Record<string, "success" | "warning" | "danger"> = { allowed: "success", needs_review: "warning", not_allowed: "danger" };
const STATE: Record<string, { l: string; v: "success" | "warning" | "muted" | "danger" }> = {
  installed: { l: "Đã cài", v: "success" }, partial: { l: "Cài thiếu file", v: "warning" }, not_installed: { l: "Chưa cài", v: "danger" },
  unknown: { l: "Chưa xác định", v: "muted" }, not_applicable: { l: "Chưa tích hợp", v: "muted" },
};
const COMPAT: Record<string, { l: string; v: "success" | "warning" | "danger" | "muted" }> = {
  compatible: { l: "Phù hợp máy", v: "success" }, limited: { l: "Hạn chế", v: "warning" }, incompatible: { l: "Không phù hợp máy", v: "danger" }, unknown: { l: "Chưa kiểm tra máy", v: "muted" },
};

function ModelCard({ m, reload }: { m: ModelEntry; reload: () => void }) {
  const act = useAction();
  const [plan, setPlan] = useState<Plan | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [ack, setAck] = useState(false);
  const poll = (j: Job) => {
    setJob(j);
    const t = setInterval(async () => {
      const n = await api.get<Job>(`/api/jobs/${j.id}`);
      setJob(n);
      if (["completed", "failed", "cancelled"].includes(n.status)) { clearInterval(t); reload(); }
    }, 1500);
  };
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle>{m.name}</CardTitle>
          <Badge variant="muted">Phase {m.phase}</Badge>
          <Badge variant={STATE[m.install_status.state]?.v ?? "muted"}>{STATE[m.install_status.state]?.l}</Badge>
          <Badge variant={COMPAT[m.compatibility.status].v}>{COMPAT[m.compatibility.status].l}</Badge>
          {!m.verified_in_app && <Badge variant="warning">Chưa kiểm chứng trên GPU</Badge>}
        </div>
        <CardDescription>{m.description}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className={`rounded-lg border p-3 ${m.license.commercial_use === "allowed" ? "border-emerald-200 bg-emerald-50" : m.license.commercial_use === "needs_review" ? "border-amber-200 bg-amber-50" : "border-red-200 bg-red-50"}`}>
          <div className="flex items-center gap-2 font-semibold"><ShieldCheck className="size-4" /> Giấy phép: <Badge variant={CU[m.license.commercial_use]}>{m.commercial_label}</Badge></div>
          <div className="mt-1 text-xs">Code: {m.license.code} · Trọng số: {m.license.weights}</div>
          {m.license.dependencies.map((d) => <div key={d.name} className="text-xs">Phụ thuộc: {d.name} – {d.license}</div>)}
          <p className="mt-1 text-xs">{m.license.notes}</p>
          <div className="mt-1 flex flex-wrap gap-2">
            {m.license.sources.map((s) => <a key={s} href={s} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-indigo-700 underline"><ExternalLink className="size-3" />{new URL(s).hostname}{new URL(s).pathname.slice(0, 40)}</a>)}
          </div>
        </div>
        <div className="grid gap-2 text-xs text-slate-600 sm:grid-cols-4">
          <div>VRAM tối thiểu: <b>{m.requirements.min_vram_gb || "CPU"}{m.requirements.min_vram_gb ? " GB" : ""}</b></div>
          <div>VRAM khuyến nghị: <b>{m.requirements.recommended_vram_gb || "-"}{m.requirements.recommended_vram_gb ? " GB" : ""}</b></div>
          <div>RAM: <b>{m.requirements.min_ram_gb} GB</b></div>
          <div>Ổ đĩa: <b>~{m.download_size_gb || m.requirements.disk_gb} GB</b></div>
        </div>
        {m.requirements.vram_note && <p className="text-xs text-slate-500">{m.requirements.vram_note}</p>}
        <p className="text-xs text-slate-500">Máy bạn: {m.compatibility.reasons.join(" · ")}</p>
        {m.install_status.details.length > 0 && (
          <div className="grid gap-1 sm:grid-cols-2">
            {m.install_status.details.map((d) => (
              <div key={d.item} className="flex items-center gap-1.5 text-xs">{d.ok ? <CheckCircle2 className="size-3.5 text-emerald-600" /> : <XCircle className="size-3.5 text-red-500" />}{d.item}</div>
            ))}
          </div>
        )}
        {m.install_status.reason && <p className="text-xs text-slate-500">{m.install_status.reason}</p>}
        {m.install.method === "script" && m.install_status.state !== "installed" && (
          <Alert variant="info" title="Cách cài đặt">
            {m.install.notes} Chạy file <code className="font-mono">{m.install.script_windows}</code> trong thư mục ứng dụng (nhấp đúp), sau đó quay lại bấm “Kiểm tra model”.
          </Alert>
        )}
        {m.last_test.status && <Alert variant={m.last_test.status === "ok" ? "success" : "danger"} title="Lần kiểm tra gần nhất">{m.last_test.message}</Alert>}
        {m.verification_note && <p className="text-xs italic text-slate-500">{m.verification_note}</p>}

        {m.license_gate.needs_ack && !m.license_gate.acknowledged && m.license_gate.reason !== "" && m.license.commercial_use !== "not_allowed" && (
          <div className="rounded-lg border border-amber-300 p-3">
            <label className="flex items-start gap-2 text-xs"><input type="checkbox" className="mt-0.5" checked={ack} onChange={(e) => setAck(e.target.checked)} />
              Tôi đã đọc điều khoản giấy phép ở các nguồn trên và tự chịu trách nhiệm về việc sử dụng model này cho mục đích của mình.</label>
            <Button size="sm" className="mt-2" disabled={!ack || act.busy} onClick={() => act.run(async () => { await api.post(`/api/models/${m.key}/acknowledge-license`); reload(); })}>Xác nhận giấy phép</Button>
          </div>
        )}
        {!m.license_gate.allowed && m.license_gate.reason && <Alert variant="warning">{m.license_gate.reason}</Alert>}

        <div className="flex flex-wrap gap-2">
          {m.files.length > 0 && m.install_status.state !== "installed" && (
            <Button size="sm" variant="outline" disabled={act.busy} onClick={() => act.run(async () => setPlan(await api.get<Plan>(`/api/models/${m.key}/download-plan`)))}><Download />Xem dung lượng & tải</Button>
          )}
          {["installed", "unknown"].includes(m.install_status.state) && (m.engine === "native:fashn_vton" || m.files.length > 0) && (
            <Button size="sm" variant="outline" disabled={act.busy} onClick={() => act.run(async () => poll(await api.post<Job>(`/api/models/${m.key}/test`)))}><FlaskConical />Kiểm tra model</Button>
          )}
        </div>
        <ErrorBox error={act.error} />
        {plan && (
          <div className="rounded-lg border border-indigo-200 bg-indigo-50 p-3 text-xs">
            <div className="mb-1 font-semibold">Sẽ tải {plan.files.filter((f) => !f.exists).length} file (~{plan.need_gb} GB) từ nguồn chính thức – cần Internet. Ổ đĩa còn trống {plan.free_gb} GB.</div>
            {plan.files.map((f) => <div key={f.name}>{f.exists ? "✓ đã có" : "↓"} {f.name} ({f.size_gb} GB) → {f.target}</div>)}
            {plan.compatibility.status === "incompatible" && <div className="mt-1 font-semibold text-red-700">Cảnh báo: máy có thể không chạy được model này ({plan.compatibility.reasons.join("; ")}).</div>}
            {!plan.enough_space && <div className="mt-1 font-semibold text-red-700">Không đủ dung lượng ổ đĩa.</div>}
            <div className="mt-2 flex gap-2">
              <Button size="sm" disabled={!plan.enough_space || act.busy} onClick={() => act.run(async () => { poll(await api.post<Job>(`/api/models/${m.key}/download`, { confirm: true })); setPlan(null); })}>Tôi đồng ý tải</Button>
              <Button size="sm" variant="ghost" onClick={() => setPlan(null)}>Hủy</Button>
            </div>
          </div>
        )}
        {job && <JobCard job={job} />}
      </CardContent>
    </Card>
  );
}

function WorkflowImport({ onDone, modelKeys }: { onDone: () => void; modelKeys: string[] }) {
  const act = useAction();
  const [wf, setWf] = useState<Record<string, unknown> | null>(null);
  const [nodes, setNodes] = useState<{ id: string; class_type: string; title: string; inputs: Record<string, unknown> }[]>([]);
  const [form, setForm] = useState({ key: "", name: "", task: "virtual_tryon", output: "", required: "" });
  const [bind, setBind] = useState<Record<string, string>>({});
  const slots: Record<string, string[]> = {
    virtual_tryon: ["person_image", "garment_image", "seed", "steps", "category"],
    image_to_video: ["start_image", "prompt", "negative_prompt", "seed", "steps", "width", "height", "length"],
  };
  const options = nodes.flatMap((n) => Object.keys(n.inputs).map((f) => ({ v: `${n.id}:${f}`, l: `#${n.id} ${n.class_type}${n.title ? ` (${n.title})` : ""} → ${f}` })));
  const typeOf = (slot: string) => (slot.includes("image") ? "image" : ["seed", "steps", "width", "height", "length"].includes(slot) ? "int" : "text");
  return (
    <Card>
      <CardHeader>
        <CardTitle>Nhập workflow ComfyUI của bạn</CardTitle>
        <CardDescription>Trong ComfyUI: mở workflow đã chạy thành công → menu Workflow → <b>Export (API)</b>. Sau đó chọn file JSON ở đây và chỉ cho ứng dụng biết node nào nhận ảnh người mẫu, ảnh sản phẩm...</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <input type="file" accept=".json,application/json" onChange={(e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          const fd = new FormData();
          fd.append("file", f);
          act.run(async () => {
            const r = await api.form<{ workflow: Record<string, unknown>; nodes: typeof nodes }>("/api/workflows/inspect", fd);
            setWf(r.workflow); setNodes(r.nodes);
          });
        }} />
        <ErrorBox error={act.error} />
        {wf && (
          <div className="space-y-3">
            <div className="grid gap-3 md:grid-cols-3">
              <Field label="Mã (chữ thường, số, -)"><Input value={form.key} onChange={(e) => setForm({ ...form, key: e.target.value })} placeholder="catvton-local" /></Field>
              <Field label="Tên hiển thị"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
              <Field label="Loại tác vụ"><Select value={form.task} onChange={(e) => { setForm({ ...form, task: e.target.value }); setBind({}); }}><option value="virtual_tryon">Virtual Try-On</option><option value="image_to_video">Image-to-Video</option></Select></Field>
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              {slots[form.task].map((slot) => (
                <Field key={slot} label={`${slot}${["person_image", "garment_image", "start_image"].includes(slot) ? " (bắt buộc)" : " (tùy chọn)"}`}>
                  <Select value={bind[slot] ?? ""} onChange={(e) => setBind({ ...bind, [slot]: e.target.value })}>
                    <option value="">– không dùng –</option>
                    {options.map((o) => <option key={o.v} value={o.v}>{o.l}</option>)}
                  </Select>
                </Field>
              ))}
              <Field label="Model trong danh mục (để kiểm tra giấy phép)">
                <Select value={form.required} onChange={(e) => setForm({ ...form, required: e.target.value })}>
                  <option value="">– không chọn –</option>
                  {modelKeys.map((k) => <option key={k} value={k}>{k}</option>)}
                </Select>
              </Field>
            </div>
            <Button disabled={act.busy} onClick={() => act.run(async () => {
              const bindings = Object.fromEntries(Object.entries(bind).filter(([, v]) => v).map(([k, v]) => {
                const [node, field] = v.split(":");
                return [k, { node, field, type: typeOf(k) }];
              }));
              await api.post("/api/workflows", { key: form.key, name: form.name || form.key, task: form.task, workflow: wf, bindings,
                required_models: form.required ? [form.required] : [] });
              setWf(null); setNodes([]); setBind({}); onDone();
            })}><FileJson />Lưu workflow</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export default function ModelManagerPage() {
  const { data, error, reload } = useApi<{ models: ModelEntry[]; hardware_checked: boolean; commercial_use: boolean; catalog_version: string }>("/api/models");
  const { data: wfs, reload: reloadWf } = useApi<{ workflows: Workflow[] }>("/api/workflows");
  const check = useAction();
  const [checkMsg, setCheckMsg] = useState<Record<string, string>>({});
  const tasks = data ? Array.from(new Set(data.models.map((m) => m.task))) : [];
  return (
    <div>
      <PageHeader title="Model Manager" description="Danh sách model AI, giấy phép, yêu cầu phần cứng, trạng thái cài đặt. Model lớn chỉ được tải khi bạn xác nhận, từ nguồn chính thức." />
      <ErrorBox error={error} />
      {!data && !error && <Loading />}
      {data && (
        <div className="space-y-6">
          {!data.hardware_checked && <Alert variant="warning" title="Chưa kiểm tra cấu hình máy">Vào Hardware Check trước để biết model nào phù hợp.</Alert>}
          <Alert variant="info">
            Chế độ “Mục đích thương mại” đang <b>{data.commercial_use ? "BẬT" : "TẮT"}</b>{data.commercial_use ? ": model có giấy phép phi thương mại bị chặn." : "."} Danh mục giấy phép kiểm tra ngày {data.catalog_version} – luôn đọc lại nguồn chính thức trước khi dùng thương mại.
          </Alert>
          {tasks.map((t) => (
            <section key={t}>
              <h2 className="mb-3 text-lg font-semibold">{TASK_LABEL[t] ?? t}</h2>
              <div className="grid gap-4 xl:grid-cols-2">{data.models.filter((m) => m.task === t).map((m) => <ModelCard key={m.key} m={m} reload={reload} />)}</div>
            </section>
          ))}
          <section>
            <h2 className="mb-3 text-lg font-semibold">Workflow ComfyUI</h2>
            <div className="space-y-3">
              {wfs?.workflows.map((w) => (
                <Card key={w.key}><CardContent className="flex flex-wrap items-start justify-between gap-3 p-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 font-medium">{w.name}<Badge variant="muted">{w.task_label}</Badge><Badge variant={w.source === "builtin" ? "info" : "default"}>{w.source === "builtin" ? "Có sẵn" : "Của bạn"}</Badge>
                      {w.last_test.status && <Badge variant={w.last_test.status === "ok" ? "success" : "danger"}>{w.last_test.status === "ok" ? "Kiểm tra OK" : "Kiểm tra lỗi"}</Badge>}
                      {!w.enabled && <Badge variant="muted">Đã tắt</Badge>}</div>
                    <p className="mt-1 text-xs text-slate-500">{w.description}</p>
                    {(checkMsg[w.key] || w.last_test.message) && <p className="mt-1 text-xs text-slate-700">{checkMsg[w.key] || w.last_test.message}</p>}
                  </div>
                  <div className="flex gap-2">
                    <Button size="sm" variant="outline" disabled={check.busy} onClick={() => check.run(async () => {
                      const r = await api.post<{ message: string }>(`/api/workflows/${w.key}/check`); setCheckMsg((o) => ({ ...o, [w.key]: r.message })); reloadWf();
                    })}>Kiểm tra với ComfyUI</Button>
                    <Button size="sm" variant="ghost" onClick={async () => { await api.post(`/api/workflows/${w.key}/toggle`); reloadWf(); }}>{w.enabled ? "Tắt" : "Bật"}</Button>
                    {w.source !== "builtin" && <Button size="sm" variant="ghost" onClick={async () => { if (confirm("Xóa workflow?")) { await api.del(`/api/workflows/${w.key}`); reloadWf(); } }}><Trash2 /></Button>}
                  </div>
                </CardContent></Card>
              ))}
              <ErrorBox error={check.error} />
              <WorkflowImport onDone={reloadWf} modelKeys={data.models.map((m) => m.key)} />
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
