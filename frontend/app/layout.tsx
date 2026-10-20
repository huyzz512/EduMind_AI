import "@xyflow/react/dist/style.css";
import type { Metadata } from "next";
import "@/app/globals.css";
import { AuthProvider } from "@/components/auth-provider";
import { SiteShell } from "@/components/site-shell";

export const metadata: Metadata = {
  title: "EduMind AI | Học tập từ tài liệu PDF",
  description: "EduMind AI - quản lý tài liệu và xem kết quả xử lý PDF",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi">
      <body>
        {/* Provider dùng HttpOnly session cookie; tải lại trang sẽ tự khôi phục tài khoản. */}
        <AuthProvider><SiteShell>{children}</SiteShell></AuthProvider>
      </body>
    </html>
  );
}
