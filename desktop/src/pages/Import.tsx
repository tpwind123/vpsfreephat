import { FileVideo, FolderOpen, Link2, ShoppingBag, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ModelGate, useSpeechModel } from "../components/shared";
import { Button, Field, IconButton, Notice, NumberInput, Page, Section, Segmented, Toggle } from "../components/ui";
import { post } from "../lib/api";
import { inApp, pickVideos } from "../lib/native";
import { client, useAct, useCatalog, useSettings } from "../lib/queries";
import { notify, showError, useUI } from "../lib/store";

const PRESET = { short: [10, 20, 30], medium: [15, 35, 60], long: [30, 60, 90] } as const;
type Length = keyof typeof PRESET | "custom";
interface Inspect { ok: boolean; label: string; message: string }

export function Import() {
  const nav = useNavigate();
  const { dropped, setDropped, setProject } = useUI();
  const { data: st } = useSettings();
  const catalog = useCatalog();
  const { ready } = useSpeechModel();
  const [from, setFrom] = useState<"file" | "url">("file");
  const [files, setFiles] = useState<string[]>([]);
  const [path, setPath] = useState("");
  const [url, setUrl] = useState("");
  const [info, setInfo] = useState<Inspect | null>(null);
  const [rights, setRights] = useState(false);
  const [size, setSize] = useState<Length | null>(null);
  const [custom, setCustom] = useState<[number, number]>([15, 60]);
  const [count, setCount] = useState<number | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [extra, setExtra] = useState("");
  const [busy, setBusy] = useState(false);

  const add = (more: string[]) => setFiles((f) => [...new Set([...f, ...more.map((x) => x.trim().replace(/^"|"$/g, "")).filter(Boolean)])]);
  useEffect(() => { if (dropped.length) { add(dropped); setDropped([]); setFrom("file"); } }, [dropped, setDropped]);
  const inspect = useAct(() => post<Inspect>("/api/url/inspect", { url }), { done: setInfo });

  if (!st) return null;
  const a = st.analysis;
  const current: Length = size ?? ((Object.keys(PRESET) as (keyof typeof PRESET)[]).find((k) => PRESET[k][0] === a.clip_min && PRESET[k][2] === a.clip_max) ?? "custom");

  const refresh = () => Promise.all([["projects"], ["jobs"], ["catalog"]].map((queryKey) => client.invalidateQueries({ queryKey })));
  const submit = async () => {
    setBusy(true);
    try {
      const [lo, target, hi] = current !== "custom" ? PRESET[current] : size ? [custom[0], Math.round((custom[0] + custom[1]) / 2), custom[1]] : [a.clip_min, a.clip_target, a.clip_max];
      let ids = picked;
      if (extra.trim()) {
        await post("/api/catalog/import", { text: extra });
        const names = extra.split("\n").map((l) => l.split(/[|\t]/)[0].trim().toLowerCase()).filter(Boolean);
        const all = (await catalog.refetch()).data ?? [];
        ids = [...new Set([...picked, ...all.filter((c) => names.includes(c.name.toLowerCase())).map((c) => c.id)])];
      }
      const body = { settings: { analysis: { clip_min: lo, clip_target: target, clip_max: hi, clips_per_product: count ?? a.clips_per_product } }, catalog_ids: ids };
      if (from === "url") {
        const r = await post<{ id: string }>("/api/projects/from-url", { url, rights_confirmed: rights, ...body });
        await refresh();
        setProject(r.id);
        nav("/analysis");
        return;
      }
      let first = "";
      const left: string[] = [];
      for (const f of files) {
        try {
          const r = await post<{ id: string }>("/api/projects", { path: f, analyze: ready, ...body });
          first ||= r.id;
        } catch (e) { left.push(f); showError(e); }
      }
      setFiles(left);
      if (first) {
        await refresh();
        setProject(first);
        notify(ready ? "Đã bắt đầu phân tích." : "Đã nhập video. Tải model giọng nói rồi bấm Phân tích.");
        if (!left.length) nav("/analysis");
      }
    } catch (e) { showError(e); } finally { setBusy(false); }
  };

  return (
    <Page title="Nhập video">
      <ModelGate />
      <div className="grid items-start gap-5 xl:grid-cols-[1.2fr_1fr]">
        <Section title="Video livestream" actions={<Segmented label="Nguồn video" value={from} onChange={setFrom} options={[["file", "File trên máy"], ["url", "Từ liên kết"]]} />}>
          {from === "file" ? (
            <div className="space-y-4">
              <div className="flex flex-col items-center gap-3 rounded-lg border-2 border-dashed border-line bg-bg px-6 py-10 text-center">
                <FileVideo size={32} className="text-accent" aria-hidden />
                <p className="font-semibold">Kéo thả video vào cửa sổ</p>
                <p className="text-muted">MP4, MOV, MKV, WebM, TS, FLV, AVI. Video dài 2–3 giờ vẫn xử lý được.</p>
                <Button icon={FolderOpen} disabled={!inApp} onClick={async () => add(await pickVideos())}>Chọn file</Button>
              </div>
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); add([path]); setPath(""); }}>
                <input className="field" aria-label="Đường dẫn file video" placeholder="Hoặc dán đường dẫn, ví dụ D:\Livestream\toi-nay.mp4" value={path} onChange={(e) => setPath(e.target.value)} />
                <Button type="submit" disabled={!path.trim()}>Thêm</Button>
              </form>
              {files.length > 0 && (
                <ul className="divide-y divide-line rounded-md border border-line">
                  {files.map((f) => (
                    <li key={f} className="flex items-center gap-2 py-1.5 pr-1.5 pl-3">
                      <span className="min-w-0 flex-1 truncate" title={f}>{f.split(/[\\/]/).pop()}</span>
                      <IconButton icon={X} label={`Bỏ ${f}`} onClick={() => setFiles(files.filter((x) => x !== f))} />
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); inspect.mutate(); }}>
                <input className="field" type="url" aria-label="Liên kết video" placeholder="https://…/video.mp4" value={url} onChange={(e) => { setUrl(e.target.value); setInfo(null); }} />
                <Button type="submit" icon={Link2} busy={inspect.isPending} disabled={!url.trim()}>Kiểm tra</Button>
              </form>
              {info ? <Notice tone={info.ok ? "ok" : "warn"} title={info.ok ? "Tải được liên kết này" : "Không tải được từ liên kết này"}
                action={!info.ok && <Button small onClick={() => setFrom("file")}>Chọn file trên máy</Button>}>{info.message}</Notice>
                : <p className="text-muted">Dùng cho liên kết trỏ thẳng tới file video hoặc bản phát lại .m3u8 không khóa. Livestream trên TikTok, Facebook, YouTube, Shopee: hãy tải bản ghi từ trang quản lý của bạn rồi nhập file.</p>}
              {info?.ok && <Toggle checked={rights} onChange={setRights}>Tôi sở hữu video này hoặc được phép tải và sử dụng nó.</Toggle>}
            </div>
          )}
        </Section>

        <div className="space-y-5">
          <Section title="Clip mong muốn">
            <div className="space-y-4">
              <div>
                <span className="label">Độ dài mỗi clip</span>
                <Segmented label="Độ dài mỗi clip" value={current} onChange={(v) => { setSize(v); if (v === "custom") setCustom([a.clip_min, a.clip_max]); }}
                  options={[["short", "10–30 giây"], ["medium", "15–60 giây"], ["long", "30–90 giây"], ["custom", "Tự đặt"]]} />
              </div>
              {current === "custom" && (
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Ngắn nhất (giây)"><NumberInput value={size ? custom[0] : a.clip_min} min={5} max={300} onCommit={(v) => { setSize("custom"); setCustom([v, Math.max(v + 3, size ? custom[1] : a.clip_max)]); }} /></Field>
                  <Field label="Dài nhất (giây)"><NumberInput value={size ? custom[1] : a.clip_max} min={8} max={900} onCommit={(v) => { setSize("custom"); setCustom([Math.min(size ? custom[0] : a.clip_min, v - 3), v]); }} /></Field>
                </div>
              )}
              <Field label="Số clip tối đa cho mỗi sản phẩm" className="max-w-60"><NumberInput value={count ?? a.clips_per_product} min={1} max={30} onCommit={setCount} /></Field>
            </div>
          </Section>
          <Section title="Sản phẩm trong buổi live (không bắt buộc)">
            <p className="mb-3 text-muted">Cho AI biết trước tên sản phẩm thì nhận diện chính xác hơn. Bỏ trống thì AI tự tìm.</p>
            {!!catalog.data?.length && (
              <div className="mb-3 max-h-52 space-y-1.5 overflow-y-auto rounded-md border border-line bg-bg p-3">
                {catalog.data.map((c) => <Toggle key={c.id} checked={picked.includes(c.id)} onChange={(v) => setPicked(v ? [...picked, c.id] : picked.filter((x) => x !== c.id))}>{c.name}</Toggle>)}
              </div>
            )}
            <Field label="Thêm sản phẩm mới, mỗi dòng một tên" hint="Có thể ghi thêm tên gọi khác sau dấu |, ví dụ: Kem chống nắng Sunny | kem nắng, chống nắng">
              <textarea className="field" rows={3} value={extra} onChange={(e) => setExtra(e.target.value)} />
            </Field>
          </Section>
          <Button variant="primary" icon={ShoppingBag} busy={busy} className="h-11 w-full text-base" onClick={submit}
            disabled={from === "file" ? !files.length : !(info?.ok && rights)}>
            {from === "url" ? "Tải video về máy" : ready ? "Nhập và phân tích" : "Nhập video"}
          </Button>
        </div>
      </div>
    </Page>
  );
}
