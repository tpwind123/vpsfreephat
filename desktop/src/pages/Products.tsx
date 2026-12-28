import { ClipboardPaste, ExternalLink, Pencil, Plus, Search, ShoppingBag, Trash2 } from "lucide-react";
import { useState } from "react";
import { Button, Confirm, Empty, Field, IconButton, Modal, Page } from "../components/ui";
import { del, post, put } from "../lib/api";
import { openLink } from "../lib/native";
import { useAct, useCatalog } from "../lib/queries";
import { notify, showError } from "../lib/store";
import type { CatalogItem } from "../lib/types";

const BLANK = { id: "", name: "", aliases: [], category: "", price: "", url: "", notes: "", used: 0 } as CatalogItem;

export function Products() {
  const { data = [] } = useCatalog();
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<CatalogItem | null>(null);
  const [paste, setPaste] = useState(false);
  const [remove, setRemove] = useState<CatalogItem | null>(null);
  const drop = useAct((id: string) => del(`/api/catalog/${id}`), { ok: "Đã xóa sản phẩm.", refresh: [["catalog"]], done: () => setRemove(null) });
  const low = q.toLocaleLowerCase("vi");
  const rows = data.filter((c) => [c.name, ...c.aliases, c.category].join(" ").toLocaleLowerCase("vi").includes(low));
  return (
    <Page title="Thư viện sản phẩm" note="Danh sách sản phẩm bạn hay bán. Chọn chúng khi nhập video để AI nhận diện đúng tên."
      actions={<><Button icon={ClipboardPaste} onClick={() => setPaste(true)}>Dán danh sách</Button><Button variant="primary" icon={Plus} onClick={() => setEdit(BLANK)}>Thêm sản phẩm</Button></>}>
      {!data.length ? <Empty icon={ShoppingBag} title="Chưa có sản phẩm" action={<Button icon={ClipboardPaste} onClick={() => setPaste(true)}>Dán danh sách từ Excel</Button>}>Không bắt buộc. Có danh sách này, AI ghi đúng tên sản phẩm bạn dùng thay vì tự đặt.</Empty> : (
        <>
          <div className="relative mb-4 max-w-sm"><Search size={16} className="absolute top-2.5 left-3 text-muted" aria-hidden /><input className="field pl-9" aria-label="Tìm sản phẩm" placeholder="Tìm theo tên hoặc tên gọi khác" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <div className="card overflow-hidden">
            <table className="w-full table-fixed">
              <thead><tr className="border-b border-line text-left text-[13px] text-muted">
                <th className="px-4 py-2.5 font-medium">Tên</th><th className="w-[30%] font-medium">Tên gọi khác</th><th className="w-32 font-medium">Giá</th><th className="w-28 font-medium">Đã gặp</th><th className="w-32"><span className="sr-only">Thao tác</span></th>
              </tr></thead>
              <tbody className="divide-y divide-line">
                {rows.map((c) => (
                  <tr key={c.id}>
                    <td className="px-4 py-2"><p className="truncate font-medium" title={c.name}>{c.name}</p>{c.category && <p className="truncate text-[13px] text-muted">{c.category}</p>}</td>
                    <td className="truncate pr-3 text-muted">{c.aliases.join(", ")}</td><td className="truncate">{c.price}</td><td className="text-muted">{c.used ? `${c.used} video` : ""}</td>
                    <td className="pr-3"><span className="flex justify-end">
                      {/^https?:\/\//.test(c.url) && <IconButton icon={ExternalLink} label={`Mở liên kết ${c.name}`} onClick={() => void openLink(c.url).catch(showError)} />}
                      <IconButton icon={Pencil} label={`Sửa ${c.name}`} onClick={() => setEdit(c)} /><IconButton icon={Trash2} label={`Xóa ${c.name}`} onClick={() => setRemove(c)} />
                    </span></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!rows.length && <p className="p-6 text-center text-muted">Không tìm thấy “{q}”.</p>}
          </div>
        </>
      )}
      {edit && <Form item={edit} onClose={() => setEdit(null)} />}
      {paste && <Paste onClose={() => setPaste(false)} />}
      {remove && <Confirm danger title={`Xóa “${remove.name}”?`} yes="Xóa sản phẩm" busy={drop.isPending} onYes={() => drop.mutate(remove.id)} onClose={() => setRemove(null)}><p>Các dự án và clip đã có không bị ảnh hưởng.</p></Confirm>}
    </Page>
  );
}
function Form({ item, onClose }: { item: CatalogItem; onClose: () => void }) {
  const [v, setV] = useState({ ...item, aliases: item.aliases.join(", ") });
  const save = useAct(() => {
    const body = { ...v, aliases: v.aliases.split(",") };
    return item.id ? put(`/api/catalog/${item.id}`, body) : post("/api/catalog", body);
  }, { ok: "Đã lưu sản phẩm.", refresh: [["catalog"]], done: onClose });
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  return (
    <Modal title={item.id ? "Sửa sản phẩm" : "Thêm sản phẩm"} onClose={onClose}
      footer={<><Button onClick={onClose}>Quay lại</Button><Button variant="primary" busy={save.isPending} disabled={!v.name.trim()} onClick={() => save.mutate()}>Lưu</Button></>}>
      <div className="space-y-4">
        <Field label="Tên sản phẩm"><input className="field" autoFocus value={v.name} onChange={set("name")} /></Field>
        <Field label="Tên gọi khác, cách nhau bằng dấu phẩy" hint="Những cách bạn hay gọi trên live, kể cả gọi tắt."><input className="field" value={v.aliases} onChange={set("aliases")} /></Field>
        <div className="grid grid-cols-2 gap-3"><Field label="Loại"><input className="field" value={v.category} onChange={set("category")} /></Field><Field label="Giá"><input className="field" value={v.price} onChange={set("price")} /></Field></div>
        <Field label="Liên kết tiếp thị"><input className="field" value={v.url} onChange={set("url")} /></Field>
        <Field label="Ghi chú"><textarea className="field" rows={2} value={v.notes} onChange={set("notes")} /></Field>
      </div>
    </Modal>
  );
}
function Paste({ onClose }: { onClose: () => void }) {
  const [text, setText] = useState("");
  const add = useAct(() => post<{ added: number }>("/api/catalog/import", { text }), { refresh: [["catalog"]], done: (r) => { notify(r.added ? `Đã thêm ${r.added} sản phẩm.` : "Không có sản phẩm mới.", r.added ? "ok" : "info"); onClose(); } });
  return (
    <Modal title="Dán danh sách sản phẩm" onClose={onClose} footer={<><Button onClick={onClose}>Quay lại</Button><Button variant="primary" busy={add.isPending} disabled={!text.trim()} onClick={() => add.mutate()}>Thêm vào thư viện</Button></>}>
      <Field label="Mỗi dòng một sản phẩm" hint="Thứ tự: tên | tên gọi khác | giá | liên kết. Dán thẳng bốn cột từ Excel cũng được.">
        <textarea className="field font-mono text-[13px]" rows={9} autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="Kem chống nắng Sunny | kem nắng, chống nắng | 389.000đ" />
      </Field>
    </Modal>
  );
}
