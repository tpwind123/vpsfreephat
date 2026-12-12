"use client";

import { Crown, Heart, RefreshCw, Trash2, Upload, Wand2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { GeneratedImage, Job, MasterFrame, Product, Talent } from "@/lib/types";
import { ErrorBox, Thumb } from "./common";
import { CompareSlider } from "./compare";
import { ImageDrop } from "./image-upload";
import { JobCard } from "./job-card";
import { ImagePicker, TalentProductPicker } from "./selectors";
import { useJob } from "./use-job";

type Engine = { id: string; name: string; ready: boolean; status_label: string; install_state: string;
  license_gate: { reason: string }; categories: Record<string, string> };
type Engines = { engines: Engine[]; any_ready: boolean; categories: Record<string, string>; product_mapping: Record<string, string> };

export function TryOnPanel({ initialTalent = null, initialProduct = null, onMasterFrame }: {
  initialTalent?: number | null; initialProduct?: number | null; onMasterFrame?: (m: MasterFrame) => void;
}) {
  const [talentId, setTalentId] = useState<number | null>(initialTalent);
  const [productId, setProductId] = useState<number | null>(initialProduct);
  const { data: talent } = useApi<Talent>(talentId ? `/api/talents/${talentId}` : null);
  const { data: product } = useApi<Product>(productId ? `/api/products/${productId}` : null);
  const { data: eng } = useApi<Engines>("/api/tryon/engines");
  const [personImg, setPersonImg] = useState<number | null>(null);
  const [garmentImg, setGarmentImg] = useState<number | null>(null);
  const [engine, setEngine] = useState("");
  const [category, setCategory] = useState("tops");
  const [photoType, setPhotoType] = useState("model");
  const [variants, setVariants] = useState(2);
  const [seed, setSeed] = useState("");
  const act = useAction();
  const resultsPath = talentId && productId ? `/api/tryon/results?talent_id=${talentId}&product_id=${productId}` : null;
  const { data: results, reload: reloadResults } = useApi<GeneratedImage[]>(resultsPath);
  const [job, setJob] = useJob(null, () => reloadResults());
  const [compare, setCompare] = useState<GeneratedImage | null>(null);
  const [made, setMade] = useState<MasterFrame | null>(null);

  useEffect(() => {
    if (talent?.images?.length && !talent.images.some((i) => i.id === personImg)) {
      setPersonImg((talent.images.find((i) => i.role === "full_body") ?? talent.images[0]).id);
    }
  }, [talent, personImg]);
  useEffect(() => {
    if (product?.images?.length && !product.images.some((i) => i.id === garmentImg)) {
      setGarmentImg((product.images.find((i) => i.role === "front") ?? product.images[0]).id);
    }
    if (product && eng?.product_mapping[product.category]) setCategory(eng.product_mapping[product.category]);
  }, [product, garmentImg, eng]);
  useEffect(() => {
    if (eng && !engine) setEngine((eng.engines.find((e) => e.ready) ?? eng.engines[0])?.id ?? "");
  }, [eng, engine]);

  const selected = eng?.engines.find((e) => e.id === engine);
  const personUrl = useMemo(() => talent?.images?.find((i) => i.id === personImg)?.url, [talent, personImg]);
  const mkMaster = (g: GeneratedImage) => act.run(async () => {
    const m = await api.post<MasterFrame>("/api/master-frames/from-generated", { generated_image_id: g.id, confirmed: true });
    setMade(m);
    onMasterFrame?.(m);
  });

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader><CardTitle>1. Chọn người mẫu và sản phẩm</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <TalentProductPicker talentId={talentId} productId={productId} onTalent={setTalentId} onProduct={setProductId} />
          {talent && (
            <div>
              <div className="mb-1.5 text-sm font-medium">Ảnh người mẫu dùng để thử đồ <span className="text-slate-500">(nên là ảnh toàn thân/nửa người, chính diện)</span></div>
              <ImagePicker images={talent.images ?? []} value={personImg} onChange={setPersonImg} />
              {!talent.rights_confirmed && <Alert variant="warning" className="mt-2">Người mẫu này chưa được xác nhận quyền sử dụng hình ảnh. Vào <Link className="underline" href={`/talents/?id=${talent.id}`}>Model Studio</Link> để xác nhận.</Alert>}
            </div>
          )}
          {product && (
            <div>
              <div className="mb-1.5 text-sm font-medium">Ảnh sản phẩm</div>
              <ImagePicker images={product.images ?? []} value={garmentImg} onChange={setGarmentImg} />
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>2. AI Virtual Try-On</CardTitle>
          <CardDescription>AI thay trang phục lên người mẫu. Kết quả thực tế phụ thuộc model và ảnh đầu vào – hãy tạo nhiều phiên bản rồi chọn ảnh đẹp nhất.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {eng && !eng.any_ready && (
            <Alert variant="warning" title="Virtual Try-On CHƯA ĐƯỢC CẤU HÌNH">
              Chưa có engine Try-On nào sẵn sàng trên máy này (cần GPU NVIDIA và cài model). Xem <Link className="underline" href="/model-manager/">Model Manager</Link>.
              Trong lúc chờ, bạn có thể dùng phương án thay thế bên dưới: tải lên ảnh người mẫu đã mặc sản phẩm.
            </Alert>
          )}
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="Engine">
              <Select value={engine} onChange={(e) => setEngine(e.target.value)}>
                {eng?.engines.map((e) => <option key={e.id} value={e.id}>{e.name} – {e.status_label}</option>)}
              </Select>
            </Field>
            {engine === "fashn_vton" && (
              <>
                <Field label="Loại trang phục"><Select value={category} onChange={(e) => setCategory(e.target.value)}>{Object.entries(eng?.categories ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
                <Field label="Ảnh sản phẩm là"><Select value={photoType} onChange={(e) => setPhotoType(e.target.value)}><option value="model">Ảnh mặc trên người</option><option value="flat-lay">Ảnh trải phẳng</option></Select></Field>
              </>
            )}
            <Field label="Số phiên bản"><Select value={variants} onChange={(e) => setVariants(Number(e.target.value))}>{[1, 2, 3, 4].map((n) => <option key={n}>{n}</option>)}</Select></Field>
            <Field label="Seed (tùy chọn)" hint="Để trống = ngẫu nhiên"><Input value={seed} onChange={(e) => setSeed(e.target.value.replace(/\D/g, ""))} /></Field>
          </div>
          {selected && !selected.ready && <Alert variant="warning">{selected.name}: {selected.status_label}. {selected.license_gate.reason}</Alert>}
          <ErrorBox error={act.error} />
          <Button size="lg" disabled={act.busy || !selected?.ready || !personImg || !garmentImg || (job?.status === "running")}
            onClick={() => act.run(async () => setJob(await api.post<Job>("/api/tryon/jobs", {
              talent_id: talentId, product_id: productId, person_image_id: personImg, garment_image_id: garmentImg, engine,
              category: engine === "fashn_vton" ? category : null, garment_photo_type: photoType, variants,
              seed: seed ? Number(seed) : null,
            })))}>
            <Wand2 />Tạo ảnh Try-On
          </Button>
          {job && <JobCard job={job} onChange={async () => setJob(await api.get<Job>(`/api/jobs/${job.id}`))} />}
        </CardContent>
      </Card>

      {resultsPath && (
        <Card>
          <CardHeader>
            <CardTitle>3. Chọn Master Reference Frame</CardTitle>
            <CardDescription>Ảnh bạn chọn sẽ là tham chiếu cho mọi cảnh video tiếp theo, giúp giữ khuôn mặt và trang phục nhất quán.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {made && <Alert variant="success" title={`Đã lưu Master Frame #${made.id}`}>{made.source_label}</Alert>}
            {results?.length === 0 && <p className="text-sm text-slate-500">Chưa có ảnh Try-On cho cặp người mẫu – sản phẩm này.</p>}
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              {results?.map((g) => (
                <div key={g.id} className="space-y-1.5">
                  <Thumb url={g.url} onClick={() => setCompare(g)} selected={compare?.id === g.id}
                    badge={<Badge variant="default">{g.engine === "comfyui" ? `ComfyUI ${g.workflow_key}` : "FASHN VTON"}</Badge>} />
                  <div className="flex gap-1">
                    <Button size="sm" className="flex-1" onClick={() => mkMaster(g)}><Crown />Master</Button>
                    <Button size="sm" variant="outline" title="Yêu thích" onClick={async () => { await api.post(`/api/tryon/results/${g.id}/favorite`); reloadResults(); }}>
                      <Heart className={g.favorite ? "fill-red-500 text-red-500" : ""} />
                    </Button>
                    <Button size="sm" variant="ghost" title="Xóa" onClick={() => act.run(async () => { await api.del(`/api/tryon/results/${g.id}`); reloadResults(); })}><Trash2 /></Button>
                  </div>
                  <div className="text-[11px] text-slate-400">seed {g.seed}</div>
                </div>
              ))}
            </div>
            {compare && personUrl && (
              <div className="max-w-md">
                <div className="mb-1 text-sm font-medium">So sánh trước / sau</div>
                <CompareSlider before={personUrl} after={compare.url} />
              </div>
            )}
            {results && results.length > 0 && (
              <Button variant="outline" disabled={!selected?.ready} onClick={() => act.run(async () => setJob(await api.post<Job>("/api/tryon/jobs", {
                talent_id: talentId, product_id: productId, person_image_id: personImg, garment_image_id: garmentImg, engine,
                category: engine === "fashn_vton" ? category : null, garment_photo_type: photoType, variants,
              })))}><RefreshCw />Tạo lại (seed mới)</Button>
            )}
            <ManualMaster talentId={talentId!} productId={productId!} onDone={(m) => { setMade(m); onMasterFrame?.(m); }} />
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function ManualMaster({ talentId, productId, onDone }: { talentId: number; productId: number; onDone: (m: MasterFrame) => void }) {
  const act = useAction();
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-lg border border-slate-200 p-4">
      <button className="flex items-center gap-2 text-sm font-medium text-slate-700" onClick={() => setOpen(!open)}>
        <Upload className="size-4" /> Phương án thay thế: tải lên ảnh người mẫu ĐÃ mặc sản phẩm
      </button>
      {open && (
        <div className="mt-3 space-y-2">
          <p className="text-xs text-slate-500">Dùng khi máy chưa chạy được Try-On. Ảnh sẽ được ghi rõ là “Ảnh tải lên (không phải AI Try-On)”.</p>
          <ImageDrop multiple={false} busy={act.busy} label="Chọn ảnh người mẫu mặc sản phẩm" onFiles={(files) => act.run(async () => {
            const fd = new FormData();
            fd.append("file", files[0]); fd.append("talent_id", String(talentId)); fd.append("product_id", String(productId));
            onDone(await api.form<MasterFrame>("/api/master-frames/upload", fd));
          })} />
          <ErrorBox error={act.error} />
        </div>
      )}
    </div>
  );
}
