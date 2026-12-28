import { Eraser, ListChecks } from "lucide-react";
import { useState } from "react";
import { JobCard } from "../components/shared";
import { Button, Confirm, Empty, Page, Section } from "../components/ui";
import { del } from "../lib/api";
import { isActive, useAct, useJobs } from "../lib/queries";

export function Jobs() {
  const { data: jobs = [] } = useJobs();
  const [ask, setAsk] = useState(false);
  const clear = useAct(() => del("/api/jobs"), { ok: "Đã xóa lịch sử.", refresh: [["jobs"]], done: () => setAsk(false) });
  const open = jobs.filter((j) => isActive(j) || j.status === "interrupted");
  const past = jobs.filter((j) => !open.includes(j));
  return (
    <Page title="Tác vụ" note="Tắt ứng dụng giữa chừng cũng không mất tiến độ: tác vụ tiếp tục từ bước gần nhất đã xong."
      actions={past.length > 0 && <Button icon={Eraser} onClick={() => setAsk(true)}>Xóa lịch sử</Button>}>
      {!jobs.length ? <Empty icon={ListChecks} title="Chưa có tác vụ nào">Phân tích, tải model và xuất video sẽ hiện ở đây.</Empty> : (
        <div className="space-y-5">
          {open.length > 0 && <Section title={`Đang xử lý (${open.length})`}><div className="space-y-5">{open.map((j) => <JobCard key={j.id} job={j} />)}</div></Section>}
          {past.length > 0 && <Section title="Lịch sử"><div className="divide-y divide-line">{past.map((j) => <div key={j.id} className="py-3 first:pt-0 last:pb-0"><JobCard job={j} /></div>)}</div></Section>}
        </div>
      )}
      {ask && <Confirm title="Xóa lịch sử tác vụ?" yes="Xóa lịch sử" busy={clear.isPending} onYes={() => clear.mutate()} onClose={() => setAsk(false)}><p>Chỉ xóa danh sách và nhật ký của tác vụ đã kết thúc. Dự án, clip và file xuất không bị ảnh hưởng.</p></Confirm>}
    </Page>
  );
}
