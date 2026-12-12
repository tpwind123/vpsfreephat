"use client";

import { ArrowDown, ArrowUp, Clapperboard, Download, Music, Plus, Sparkles, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { api, fileUrl } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { Job, MasterFrame, Product, Video } from "@/lib/types";
import { ErrorBox, Loading, Thumb } from "./common";
import { JobCard } from "./job-card";
import { useJob } from "./use-job";

type Options = {
  durations: number[]; aspect_ratios: string[]; qualities: Record<string, string>; resolutions: Record<string, Record<string, number[]>>;
  motions: Record<string, string>; transitions: Record<string, string>; intensities: Record<string, string>; ffmpeg: boolean;
  defaults: { default_aspect_ratio: string; default_quality: string };
  ai: { available: boolean; status_label: string; reason: string; workflows: { key: string; name: string; ready: boolean; problems: string[] }[];
    motions: Record<string, string>; styles: Record<string, string> };
};
type SceneDraft = { key: string; source_type: "master_frame" | "reference_image"; source_id: number; url: string; motion: string; text: string };
type Source = { source_type: "master_frame" | "reference_image"; source_id: number; url: string; label: string };

const AI_MOTION_VI: Record<string, string> = {
  catwalk: "Catwalk", walk: "Đi bộ", turn: "Xoay người", side_turn: "Quay nghiêng", pose: "Tạo dáng", showcase: "Giới thiệu trang phục",
  touch_fabric: "Chạm nhẹ vào vải", hand_present: "Đưa tay giới thiệu", approach: "Tiến gần camera", step_back: "Lùi xa camera",
};
const AI_STYLE_VI: Record<string, string> = { natural: "Tự nhiên", luxury: "Sang trọng", fashion: "Thời trang", dynamic: "Năng động", gentle: "Nhẹ nhàng", professional: "Chuyên nghiệp" };
const PHOTO_SEQ = ["zoom_in", "pan_right", "ken_burns", "zoom_out", "pan_left", "pan_up"];

async function uploadAudio(file: File) {
  const fd = new FormData();
  fd.append("file", file);
  return api.form<{ path: string; duration_s: number | null; filename: string }>("/api/uploads/audio", fd);
}

export function VideoBuilder({ talentId, productId, preselect }: { talentId?: number | null; productId?: number | null; preselect?: MasterFrame | null }) {
  const { data: opts, error: optErr } = useApi<Options>("/api/videos/options");
  const mfPath = `/api/master-frames?${talentId ? `talent_id=${talentId}&` : ""}${productId ? `product_id=${productId}` : ""}`;
  const { data: frames } = useApi<MasterFrame[]>(mfPath);
  const { data: product } = useApi<Product>(productId ? `/api/products/${productId}` : null);
  const [kind, setKind] = useState<"photo_motion" | "ai_generated">("photo_motion");
  const [scenes, setScenes] = useState<SceneDraft[]>([]);
  const [s, setS] = useState({ title: "", aspect_ratio: "9:16", quality: "standard", duration: 15, transition: "fade", intensity: "medium",
    music_volume: 0.35, voice_volume: 1.0, workflow_key: "", style: "natural", camera: "", extra_prompt: "", scene_duration: 5 });
  const [music, setMusic] = useState<{ path: string; filename: string } | null>(null);
  const [voice, setVoice] = useState<{ path: string; filename: string; duration_s: number | null } | null>(null);
  const [logo, setLogo] = useState<{ path: string; url: string } | null>(null);
  const act = useAction();
  const [video, setVideo] = useState<Video | null>(null);
  const [job, setJob] = useJob(null, async (j) => setVideo(await api.get<Video>(`/api/videos/${j.payload.video_id}`)));

  useEffect(() => { if (opts) setS((o) => ({ ...o, aspect_ratio: opts.defaults.default_aspect_ratio, quality: opts.defaults.default_quality })); }, [opts]);
  useEffect(() => { if (opts?.ai.workflows.length) setS((o) => ({ ...o, workflow_key: (opts.ai.workflows.find((w) => w.ready) ?? opts.ai.workflows[0]).key })); }, [opts]);
  useEffect(() => {
    if (preselect && !scenes.some((x) => x.source_type === "master_frame" && x.source_id === preselect.id)) {
      setScenes([0, 1, 2].map((i) => ({ key: `${Date.now()}-${i}`, source_type: "master_frame", source_id: preselect.id, url: preselect.url,
        motion: PHOTO_SEQ[i], text: i === 0 ? "" : "" })));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preselect]);

  const sources: Source[] = [
    ...(frames ?? []).filter((m) => m.confirmed).map((m) => ({ source_type: "master_frame" as const, source_id: m.id, url: m.url,
      label: m.source === "ai_tryon" ? `Master #${m.id} (AI)` : `Master #${m.id} (tải lên)` })),
    ...((kind === "photo_motion" ? product?.images : []) ?? []).map((i) => ({ source_type: "reference_image" as const, source_id: i.id, url: i.url, label: `Sản phẩm: ${i.role}` })),
  ];
  const motionList = kind === "photo_motion" ? opts?.motions ?? {} : Object.fromEntries(Object.keys(opts?.ai.motions ?? {}).map((k) => [k, AI_MOTION_VI[k] ?? k]));
  const addScene = (src: Source) => setScenes((sc) => [...sc, { key: `${Date.now()}-${sc.length}`, source_type: src.source_type, source_id: src.source_id,
    url: src.url, motion: kind === "photo_motion" ? PHOTO_SEQ[sc.length % PHOTO_SEQ.length] : "pose", text: "" }]);
  const move = (i: number, d: number) => setScenes((sc) => { const n = [...sc]; const [x] = n.splice(i, 1); n.splice(i + d, 0, x); return n; });
  const switchKind = (k: "photo_motion" | "ai_generated") => {
    setKind(k);
    setScenes((sc) => sc.filter((x) => k === "photo_motion" || x.source_type === "master_frame")
      .map((x, i) => ({ ...x, motion: k === "photo_motion" ? PHOTO_SEQ[i % PHOTO_SEQ.length] : "pose" })));
  };
  const totalAi = scenes.length * s.scene_duration;

  if (optErr) return <ErrorBox error={optErr} />;
  if (!opts) return <Loading />;
  return (
    <div className="space-y-6">
      <div className="grid gap-3 md:grid-cols-2">
        <button onClick={() => switchKind("photo_motion")} className={`rounded-xl border p-4 text-left ${kind === "photo_motion" ? "border-indigo-600 bg-indigo-50 ring-2 ring-indigo-500" : "border-slate-200 bg-white"}`}>
          <div className="flex items-center gap-2 font-semibold"><Clapperboard className="size-4" />Photo Motion Video <Badge variant={opts.ffmpeg ? "success" : "danger"}>{opts.ffmpeg ? "SẴN SÀNG" : "CẦN FFMPEG"}</Badge></div>
          <p className="mt-1 text-xs text-slate-600">Chuyển động camera (zoom, lia) trên ảnh tĩnh bằng FFmpeg + chữ, logo, nhạc. Chạy trên mọi máy. <b>Không phải video AI.</b></p>
        </button>
        <button onClick={() => switchKind("ai_generated")} className={`rounded-xl border p-4 text-left ${kind === "ai_generated" ? "border-indigo-600 bg-indigo-50 ring-2 ring-indigo-500" : "border-slate-200 bg-white"}`}>
          <div className="flex items-center gap-2 font-semibold"><Sparkles className="size-4" />AI Generated Video <Badge variant={opts.ai.available ? "warning" : "muted"}>{opts.ai.status_label}</Badge></div>
          <p className="mt-1 text-xs text-slate-600">Model Image-to-Video (Wan 2.2 qua ComfyUI) tạo chuyển động thật cho người mẫu. Cần GPU NVIDIA ≥ 8 GB.</p>
        </button>
      </div>
      {kind === "ai_generated" && !opts.ai.available && (
        <Alert variant="warning" title="AI Video CHƯA ĐƯỢC CẤU HÌNH">
          {opts.ai.reason} {opts.ai.workflows.flatMap((w) => w.problems).join(" · ")} — <Link className="underline" href="/model-manager/">Mở Model Manager</Link>. Bạn vẫn có thể dùng Photo Motion Video.
        </Alert>
      )}

      <Card>
        <CardHeader><CardTitle>Cảnh video</CardTitle><CardDescription>Chọn ảnh nguồn để thêm cảnh. Mỗi cảnh được dựng riêng, cảnh lỗi có thể dựng lại mà không làm lại toàn bộ video.</CardDescription></CardHeader>
        <CardContent className="space-y-4">
          {sources.length === 0 ? (
            <Alert variant="info">Chưa có Master Reference Frame đã xác nhận{talentId || productId ? " cho lựa chọn này" : ""}. Tạo ở trang <Link className="underline" href="/tryon/">Virtual Try-On</Link> (có phương án tải ảnh lên).</Alert>
          ) : (
            <div className="grid grid-cols-4 gap-2 sm:grid-cols-6 lg:grid-cols-8">
              {sources.map((src) => (
                <div key={`${src.source_type}-${src.source_id}`} className="relative">
                  <Thumb url={src.url} onClick={() => addScene(src)} />
                  <div className="mt-0.5 truncate text-[10px] text-slate-500">{src.label}</div>
                  <Plus className="absolute right-1 top-1 size-5 rounded-full bg-indigo-600 p-0.5 text-white" />
                </div>
              ))}
            </div>
          )}
          <div className="space-y-2">
            {scenes.map((sc, i) => (
              <div key={sc.key} className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 p-2">
                <div className="w-6 text-center text-sm font-semibold text-slate-500">{i + 1}</div>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={fileUrl(sc.url)} alt="" className="h-16 w-12 rounded object-cover" />
                <Select className="w-52" value={sc.motion} onChange={(e) => setScenes((x) => x.map((y) => (y.key === sc.key ? { ...y, motion: e.target.value } : y)))}>
                  {Object.entries(motionList).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </Select>
                <Input className="min-w-[200px] flex-1" placeholder="Chữ hiển thị (tùy chọn), VD: Mua ngay – link ở bio" value={sc.text} maxLength={300}
                  onChange={(e) => setScenes((x) => x.map((y) => (y.key === sc.key ? { ...y, text: e.target.value } : y)))} />
                <div className="flex">
                  <Button size="icon" variant="ghost" disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp /></Button>
                  <Button size="icon" variant="ghost" disabled={i === scenes.length - 1} onClick={() => move(i, 1)}><ArrowDown /></Button>
                  <Button size="icon" variant="ghost" onClick={() => setScenes((x) => x.filter((y) => y.key !== sc.key))}><Trash2 /></Button>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Cài đặt video</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="Tiêu đề"><Input value={s.title} onChange={(e) => setS({ ...s, title: e.target.value })} placeholder="VD: Áo linen – TikTok" /></Field>
            <Field label="Tỉ lệ khung hình"><Select value={s.aspect_ratio} onChange={(e) => setS({ ...s, aspect_ratio: e.target.value })}>{opts.aspect_ratios.map((a) => <option key={a}>{a}</option>)}</Select></Field>
            <Field label="Chất lượng" hint={opts.resolutions[s.aspect_ratio]?.[s.quality]?.join("×")}><Select value={s.quality} onChange={(e) => setS({ ...s, quality: e.target.value })}>{Object.entries(opts.qualities).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
            {kind === "photo_motion" ? (
              <Field label="Thời lượng"><Select value={s.duration} onChange={(e) => setS({ ...s, duration: Number(e.target.value) })}>{opts.durations.map((d) => <option key={d} value={d}>{d} giây</option>)}</Select></Field>
            ) : (
              <Field label="Thời lượng mỗi cảnh AI" hint={`Tổng ≈ ${totalAi.toFixed(0)} giây (model tạo tối đa ~5 giây/cảnh)`}><Select value={s.scene_duration} onChange={(e) => setS({ ...s, scene_duration: Number(e.target.value) })}>{[2, 3, 4, 5].map((d) => <option key={d} value={d}>{d} giây</option>)}</Select></Field>
            )}
            <Field label="Chuyển cảnh"><Select value={s.transition} onChange={(e) => setS({ ...s, transition: e.target.value })}>{Object.entries(opts.transitions).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
            {kind === "photo_motion" && <Field label="Mức chuyển động camera"><Select value={s.intensity} onChange={(e) => setS({ ...s, intensity: e.target.value })}>{Object.entries(opts.intensities).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>}
            {kind === "ai_generated" && (
              <>
                <Field label="Workflow AI"><Select value={s.workflow_key} onChange={(e) => setS({ ...s, workflow_key: e.target.value })}>{opts.ai.workflows.map((w) => <option key={w.key} value={w.key}>{w.name}{w.ready ? "" : " (chưa sẵn sàng)"}</option>)}</Select></Field>
                <Field label="Phong cách"><Select value={s.style} onChange={(e) => setS({ ...s, style: e.target.value })}>{Object.keys(opts.ai.styles).map((k) => <option key={k} value={k}>{AI_STYLE_VI[k] ?? k}</option>)}</Select></Field>
                <Field label="Chuyển động camera (tiếng Anh)" hint="VD: slow dolly in, static camera"><Input value={s.camera} onChange={(e) => setS({ ...s, camera: e.target.value })} /></Field>
              </>
            )}
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded-lg border border-slate-200 p-3">
              <div className="mb-2 flex items-center gap-2 text-sm font-medium"><Music className="size-4" />Nhạc nền</div>
              {music ? <div className="flex items-center justify-between text-xs"><span className="truncate">{music.filename}</span><button onClick={() => setMusic(null)}><X className="size-4" /></button></div>
                : <input type="file" accept="audio/*" className="text-xs" onChange={(e) => { const f = e.target.files?.[0]; if (f) act.run(async () => setMusic(await uploadAudio(f))); }} />}
              <Field label={`Âm lượng ${Math.round(s.music_volume * 100)}%`}><input type="range" min={0} max={1} step={0.05} value={s.music_volume} onChange={(e) => setS({ ...s, music_volume: Number(e.target.value) })} className="w-full" /></Field>
              <p className="text-[11px] text-slate-500">Chỉ dùng nhạc bạn có quyền sử dụng.</p>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <div className="mb-2 text-sm font-medium">Giọng đọc (file của bạn)</div>
              {voice ? <div className="flex items-center justify-between text-xs"><span className="truncate">{voice.filename} ({voice.duration_s}s)</span><button onClick={() => setVoice(null)}><X className="size-4" /></button></div>
                : <input type="file" accept="audio/*" className="text-xs" onChange={(e) => { const f = e.target.files?.[0]; if (f) act.run(async () => setVoice(await uploadAudio(f))); }} />}
              <Field label={`Âm lượng ${Math.round(s.voice_volume * 100)}%`}><input type="range" min={0} max={2} step={0.05} value={s.voice_volume} onChange={(e) => setS({ ...s, voice_volume: Number(e.target.value) })} className="w-full" /></Field>
              <p className="text-[11px] text-slate-500">TTS tiếng Việt offline sẽ có ở Phase 3.</p>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <div className="mb-2 text-sm font-medium">Logo (góc trên phải)</div>
              {logo ? <div className="flex items-center justify-between text-xs">{/* eslint-disable-next-line @next/next/no-img-element */}<img src={fileUrl(logo.url)} alt="" className="h-10" /><button onClick={() => setLogo(null)}><X className="size-4" /></button></div>
                : <input type="file" accept="image/png,image/jpeg,image/webp" className="text-xs" onChange={(e) => { const f = e.target.files?.[0]; if (f) { const fd = new FormData(); fd.append("file", f); act.run(async () => setLogo(await api.form("/api/uploads/logo", fd))); } }} />}
              {kind === "ai_generated" && <p className="mt-1 text-[11px] text-slate-500">Logo hiện chỉ áp dụng cho Photo Motion.</p>}
            </div>
          </div>
          <ErrorBox error={act.error} />
          <Button size="lg" disabled={act.busy || scenes.length === 0 || (kind === "ai_generated" && !opts.ai.available) || (kind === "photo_motion" && !opts.ffmpeg)}
            onClick={() => act.run(async () => {
              const r = await api.post<{ video: Video; job: Job }>("/api/videos", {
                ...s, kind, talent_id: talentId ?? null, product_id: productId ?? null,
                music_path: music?.path ?? null, voice_path: voice?.path ?? null, logo_path: kind === "photo_motion" ? logo?.path ?? null : null,
                scenes: scenes.map(({ source_type, source_id, motion, text }) => ({ source_type, source_id, motion, text })),
              });
              setVideo(r.video);
              setJob(r.job);
            })}>
            <Clapperboard />{kind === "photo_motion" ? "Dựng Photo Motion Video" : "Tạo AI Video"}
          </Button>
          {job && <JobCard job={job} onChange={async () => setJob(await api.get<Job>(`/api/jobs/${job.id}`))} />}
          {video && video.status === "completed" && video.url && (
            <div className="flex flex-wrap items-start gap-4">
              <video src={fileUrl(video.url)} controls className="max-h-[480px] rounded-lg bg-black" />
              <div className="space-y-2 text-sm">
                <Badge variant={video.kind === "photo_motion" ? "info" : "default"}>{video.kind_label}</Badge>
                <div>{video.width}×{video.height} · {video.duration_s}s · dựng trong {video.render_seconds}s</div>
                <a href={fileUrl(`/api/videos/${video.id}/download`)}><Button variant="success"><Download />Tải MP4</Button></a>
                <div><Link className="text-indigo-600 underline" href={`/videos/?id=${video.id}`}>Xem chi tiết các cảnh</Link></div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
