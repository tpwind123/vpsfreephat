"use client";

import {
  BarChart3, BookOpen, Boxes, Clapperboard, Cpu, Factory, Film, LayoutDashboard, ListChecks, Megaphone,
  Scissors, Settings, Shirt, Sparkles, UserRound, Wand2, Move,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const NAV: { href: string; label: string; icon: React.ElementType; phase?: number }[] = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/create/", label: "Tạo video", icon: Sparkles },
  { href: "/tryon/", label: "Virtual Try-On", icon: Wand2 },
  { href: "/talents/", label: "Model Studio", icon: UserRound },
  { href: "/products/", label: "Product Library", icon: Shirt },
  { href: "/motion/", label: "AI Motion", icon: Move },
  { href: "/video/", label: "Video Generator", icon: Clapperboard },
  { href: "/editor/", label: "Video Editor", icon: Scissors, phase: 3 },
  { href: "/bulk/", label: "Bulk Video Factory", icon: Factory, phase: 3 },
  { href: "/campaigns/", label: "Campaign Manager", icon: Megaphone, phase: 3 },
  { href: "/analytics/", label: "Video Analytics", icon: BarChart3 },
  { href: "/model-manager/", label: "Model Manager", icon: Boxes },
  { href: "/hardware/", label: "Hardware Check", icon: Cpu },
  { href: "/settings/", label: "Settings", icon: Settings },
];
const EXTRA = [
  { href: "/videos/", label: "Thư viện video", icon: Film },
  { href: "/jobs/", label: "Tác vụ", icon: ListChecks },
  { href: "/guide/", label: "Hướng dẫn cài đặt", icon: BookOpen },
];

export function Sidebar() {
  const path = usePathname() || "/";
  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href.replace(/\/$/, "")));
  const item = (n: (typeof NAV)[number]) => (
    <Link
      key={n.href}
      href={n.href}
      className={cn(
        "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
        active(n.href) ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800 hover:text-white",
      )}
    >
      <n.icon className="size-4 shrink-0" />
      <span className="flex-1 truncate">{n.label}</span>
      {n.phase && <span className="rounded bg-slate-700 px-1.5 text-[10px] text-slate-300">P{n.phase}</span>}
    </Link>
  );
  return (
    <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col bg-slate-900 lg:flex">
      <div className="flex items-center gap-2 px-5 py-5">
        <div className="flex size-9 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-fuchsia-500">
          <Sparkles className="size-5 text-white" />
        </div>
        <div className="leading-tight">
          <div className="text-sm font-bold text-white">AI Affiliate</div>
          <div className="text-xs text-slate-400">Video Studio Pro</div>
        </div>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-4">
        {NAV.map(item)}
        <div className="my-3 border-t border-slate-800" />
        {EXTRA.map(item)}
      </nav>
      <div className="border-t border-slate-800 px-5 py-3 text-xs text-slate-500">Local AI First · v0.1.0</div>
    </aside>
  );
}

export function MobileNav() {
  const path = usePathname() || "/";
  return (
    <div className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-3 py-2 lg:hidden">
      {[...NAV, ...EXTRA].map((n) => (
        <Link
          key={n.href}
          href={n.href}
          className={cn(
            "whitespace-nowrap rounded-md px-3 py-1.5 text-xs",
            (n.href === "/" ? path === "/" : path.startsWith(n.href.replace(/\/$/, "")))
              ? "bg-indigo-600 text-white"
              : "bg-slate-100 text-slate-700",
          )}
        >
          {n.label}
        </Link>
      ))}
    </div>
  );
}
