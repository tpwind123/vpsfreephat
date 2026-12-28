import { Boxes, Clapperboard, Download, Gauge, HardDriveDownload, LayoutDashboard, ListChecks, Scissors, Settings as Cog, ShoppingBag, Upload } from "lucide-react";
import { Component, type ReactNode, useCallback, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { Button, Progress, Toasts } from "./components/ui";
import { connect } from "./lib/api";
import { onFileDrop } from "./lib/native";
import { client, isActive, useJobEvents, useJobs, useSettings } from "./lib/queries";
import { useUI } from "./lib/store";
import { Analysis } from "./pages/Analysis";
import { Clips } from "./pages/Clips";
import { Dashboard } from "./pages/Dashboard";
import { Editor } from "./pages/Editor";
import { Exports } from "./pages/Exports";
import { Import } from "./pages/Import";
import { Jobs } from "./pages/Jobs";
import { Models } from "./pages/Models";
import { Products } from "./pages/Products";
import { Settings } from "./pages/Settings";

const NAV = [
  ["/", "Tổng quan", LayoutDashboard], ["/import", "Nhập video", Upload], ["/analysis", "Phân tích AI", Gauge], ["/clips", "Thư viện clip", Clapperboard],
  ["/editor", "Chỉnh sửa clip", Scissors], ["/exports", "Xuất video", Download], null,
  ["/products", "Thư viện sản phẩm", ShoppingBag], ["/jobs", "Tác vụ", ListChecks], ["/models", "Model AI", Boxes], ["/settings", "Cài đặt", Cog],
] as const;

export function App() {
  const [state, setState] = useState<"wait" | "ok" | string>("wait");
  const start = useCallback(() => {
    setState("wait");
    connect().then(() => setState("ok"), (e: unknown) => setState(e instanceof Error ? e.message : String(e)));
  }, []);
  useEffect(start, [start]);
  if (state !== "ok")
    return (
      <main className="flex h-full flex-col items-center justify-center gap-4 p-8 text-center">
        <Clapperboard size={40} className="text-accent" aria-hidden />
        {state === "wait" ? <p className="text-muted">Đang khởi động bộ xử lý video…</p> : (
          <>
            <h1 className="text-lg font-semibold">Chưa khởi động được bộ xử lý video</h1>
            <p className="max-w-xl break-words text-muted">{state}</p>
            <Button variant="primary" onClick={start}>Thử lại</Button>
          </>
        )}
      </main>
    );
  return <Shell />;
}

function useTheme() {
  const { data } = useSettings();
  const theme = data?.theme ?? "dark";
  useEffect(() => {
    const mq = matchMedia("(prefers-color-scheme: light)");
    const apply = () => { document.documentElement.dataset.theme = theme === "system" ? (mq.matches ? "light" : "dark") : theme; };
    apply();
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, [theme]);
}

function Shell() {
  useJobEvents();
  useTheme();
  const nav = useNavigate();
  const [hover, setHover] = useState(false);
  const setDropped = useUI((s) => s.setDropped);
  useEffect(() => onFileDrop((files) => { if (files.length) { setDropped(files); nav("/import"); } }, setHover), [nav, setDropped]);
  return (
    <div className="flex h-full">
      <nav aria-label="Chính" className="flex w-56 shrink-0 flex-col border-r border-line bg-panel">
        <div className="flex items-center gap-2.5 px-4 pt-5 pb-4">
          <Clapperboard size={24} className="text-accent" aria-hidden />
          <span className="leading-tight font-semibold">AI Affiliate<br />Video Cutter</span>
        </div>
        <ul className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2">
          {NAV.map((n, i) => n === null ? <li key={i} className="mx-2 my-2 border-t border-line" aria-hidden /> : (
            <li key={n[0]}>
              <NavLink to={n[0]} end={n[0] === "/"} className={({ isActive: on }) => `flex h-9 items-center gap-3 rounded-md px-3 ${on ? "bg-accent-soft font-semibold text-ink" : "text-muted hover:bg-raised hover:text-ink"}`}>
                {(() => { const I = n[2]; return <I size={18} aria-hidden />; })()}{n[1]}
              </NavLink>
            </li>
          ))}
        </ul>
        <RunningJob />
      </nav>
      <main className="min-w-0 flex-1 overflow-y-auto">
        <Guard>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/import" element={<Import />} />
            <Route path="/analysis" element={<Analysis />} />
            <Route path="/clips" element={<Clips />} />
            <Route path="/editor/:id?" element={<Editor />} />
            <Route path="/exports" element={<Exports />} />
            <Route path="/products" element={<Products />} />
            <Route path="/jobs" element={<Jobs />} />
            <Route path="/models" element={<Models />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Guard>
      </main>
      {hover && (
        <div className="fixed inset-3 z-50 flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed border-accent bg-bg/90 text-lg font-semibold">
          <HardDriveDownload size={40} className="text-accent" aria-hidden />Thả video để nhập
        </div>
      )}
      <Toasts />
    </div>
  );
}

function RunningJob() {
  const { data, isError } = useJobs();
  if (isError) return <p role="alert" className="m-3 rounded-md bg-bad/15 p-3 text-[13px] text-bad">Mất kết nối với bộ xử lý. Đang thử lại…</p>;
  const active = data?.filter(isActive) ?? [];
  const j = active.find((x) => x.status === "running") ?? active[0];
  if (!j) return null;
  return (
    <NavLink to="/jobs" className="m-2 block rounded-md bg-raised p-3 text-[13px] hover:brightness-110">
      <span className="mb-1 block truncate font-medium">{j.title}</span>
      <Progress value={j.progress} label={j.title} tone={j.status === "paused" ? "muted" : "accent"} />
      <span className="mt-1 flex justify-between text-muted tabular-nums"><span>{Math.round(j.progress * 100)}%</span>{active.length > 1 && <span>+{active.length - 1} tác vụ</span>}</span>
    </NavLink>
  );
}

/** Một màn hình lỗi không được làm trắng cả ứng dụng. */
class Guard extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="p-10">
        <h1 className="text-lg font-semibold">Màn hình này gặp lỗi</h1>
        <p className="my-3 text-muted">Dữ liệu của bạn không bị ảnh hưởng. {this.state.error.message}</p>
        <Button variant="primary" onClick={() => { void client.invalidateQueries(); this.setState({ error: null }); }}>Tải lại màn hình</Button>
      </div>
    );
  }
}
