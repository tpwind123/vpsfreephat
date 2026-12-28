import { Pause, Play, RotateCcw } from "lucide-react";
import { type Ref, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { media, post } from "../lib/api";
import { boxRatio, cropCenter, place } from "../lib/crop";
import { clock } from "../lib/format";
import { isActive, useAct, useJobs } from "../lib/queries";
import type { Clip, ProjectDetail } from "../lib/types";
import { Button, IconButton, Notice, Progress } from "./ui";

/** Bộ dựng phụ đề tính cỡ chữ theo chiều cao dòng (winAscent + winDescent của Be Vietnam Pro). */
const ASS_LINE = 1.526;
export interface PlayerHandle { seek: (t: number, play?: boolean) => void; time: () => number }

/** Phát ngay từ video gốc, phủ khung cắt và phụ đề lên trên: sửa gì thấy liền, không phải chờ dựng. */
export function ClipPlayer({ clip, project, onTime, ref, maxHeight = "70vh" }: {
  clip: Clip; project: ProjectDetail; onTime?: (t: number) => void; ref?: Ref<PlayerHandle>; maxHeight?: string;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const [t, setT] = useState(clip.start);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const jobs = useJobs();
  const proxy = useAct(() => post(`/api/projects/${project.id}/proxy`), { refresh: [["jobs"]] });

  const v = project.media_info.video;
  const srcRatio = v ? v.width / v.height : 16 / 9;
  const ratio = boxRatio(project.effective_settings.export.aspect, srcRatio);
  const style = { ...project.effective_settings.subtitle, ...clip.style };
  const src = useMemo(() => media(`source/${project.id}`, { v: project.has_proxy ? 1 : 0 }), [project.id, project.has_proxy]);

  const seek = (to: number, play?: boolean) => {
    const el = video.current;
    if (!el) return;
    el.currentTime = to;
    setT(to);
    if (play) void el.play().catch(() => setFailed(true));
  };
  useImperativeHandle(ref, () => ({ seek, time: () => video.current?.currentTime ?? clip.start }));
  useEffect(() => { setT(clip.start); seek(clip.start); }, [clip.id, clip.start]);
  useEffect(() => { setFailed(false); setReady(false); }, [src]);

  useEffect(() => {
    let raf = 0;
    const tick = () => {
      const el = video.current;
      if (el && !el.paused) {
        if (el.currentTime >= clip.end) { el.pause(); el.currentTime = clip.end; }
        setT(el.currentTime);
        onTime?.(el.currentTime);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [clip.end, onTime]);

  if (!project.source_exists && !project.has_proxy)
    return <Notice tone="bad" title="Không tìm thấy video gốc">Video đã bị chuyển hoặc xóa. Vào màn Phân tích để chỉ lại vị trí file.</Notice>;
  if (!project.playable || failed) {
    const job = jobs.data?.find((j) => j.kind === "proxy" && j.project_id === project.id && isActive(j));
    return (
      <Notice tone="info" title="Định dạng video này không phát trực tiếp được"
        action={!job && <Button variant="primary" busy={proxy.isPending} onClick={() => proxy.mutate()}>Tạo bản xem nhẹ</Button>}>
        {job ? <><p className="mb-2">Đang tạo bản xem nhẹ, xong sẽ tự mở.</p><Progress value={job.progress} label="Tạo bản xem nhẹ" /></>
          : "Tạo một bản 480p để xem trong ứng dụng. File xuất vẫn dùng video gốc, không giảm chất lượng."}
      </Notice>
    );
  }

  const rel = t - clip.start;
  const cue = clip.cues?.find((c) => rel >= c.start && rel < c.end);
  const fit = clip.crop.mode === "fit";
  const box = place(srcRatio, ratio, cropCenter(clip.crop, rel));
  const wide = ratio > 1;
  const unit = (100 / 1920) * (wide ? 1.45 : 1); // cùng quy tắc cỡ chữ với to_ass() ở backend
  const toggle = () => {
    const el = video.current;
    if (!el) return;
    if (!el.paused) el.pause();
    else { if (el.currentTime >= clip.end - 0.05 || el.currentTime < clip.start) el.currentTime = clip.start; void el.play().catch(() => setFailed(true)); }
  };
  return (
    <div className="mx-auto" style={{ maxWidth: `calc(${maxHeight} * ${ratio})` }}>
      <div className="relative w-full overflow-hidden rounded-lg bg-black" style={{ aspectRatio: String(ratio), containerType: "size" }}>
        {!ready && <img src={media(`frame/${project.id}`, { t: Math.floor(clip.start) })} alt="" className="absolute max-w-none" style={fit ? { width: "100%", height: "100%", objectFit: "contain" } : box} />}
        <video ref={video} src={src} preload="metadata" playsInline onError={() => setFailed(true)} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
          onLoadedMetadata={() => seek(clip.start)} onSeeked={() => setReady(true)} onClick={toggle}
          className="absolute max-w-none" style={fit ? { width: "100%", height: "100%", objectFit: "contain" } : { ...box, objectFit: "fill" }} />
        {cue && style.enabled && project.effective_settings.export.burn_subtitles && (
          <p className="pointer-events-none absolute inset-x-[6%] text-center font-bold whitespace-pre-line"
            style={{ bottom: `${((style.margin_v * (wide ? 0.5 : 1)) / 1920) * 100}cqh`, fontSize: `${(style.size / ASS_LINE) * unit}cqh`, lineHeight: ASS_LINE, color: style.color,
              paintOrder: "stroke fill", WebkitTextStroke: `${style.outline * 2 * unit}cqh ${style.outline_color}` }}>
            {style.uppercase ? cue.text.toLocaleUpperCase("vi") : cue.text}
          </p>
        )}
      </div>
      <div className="mt-2 flex items-center gap-2">
        <IconButton icon={playing ? Pause : Play} label={playing ? "Tạm dừng" : "Phát"} onClick={toggle} />
        <input type="range" aria-label="Vị trí phát" min={clip.start} max={clip.end} step={0.05} value={Math.min(clip.end, Math.max(clip.start, t))}
          onChange={(e) => { seek(Number(e.target.value)); onTime?.(Number(e.target.value)); }} className="h-1 min-w-0 flex-1 accent-(--accent)" />
        <span className="text-[13px] text-muted tabular-nums">{clock(Math.max(0, rel))} / {clock(clip.end - clip.start)}</span>
        <IconButton icon={RotateCcw} label="Phát lại từ đầu" onClick={() => seek(clip.start, true)} />
      </div>
    </div>
  );
}
