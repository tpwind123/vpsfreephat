import type { Metadata } from "next";
import { MobileNav, Sidebar } from "@/components/sidebar";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Affiliate Video Studio Pro",
  description: "Tạo video Affiliate thời trang bằng AI chạy trên máy tính của bạn",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi">
      <body className="antialiased">
        <div className="flex min-h-screen">
          <Sidebar />
          <div className="min-w-0 flex-1">
            <MobileNav />
            <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">{children}</main>
          </div>
        </div>
      </body>
    </html>
  );
}
