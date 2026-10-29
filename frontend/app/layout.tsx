import "@xyflow/react/dist/style.css";
import type { Metadata } from "next";
import "@/app/globals.css";
import { Be_Vietnam_Pro } from "next/font/google";

// Next.js downloads and self-hosts both Vietnamese and Latin subsets at build time.
const beVietnam = Be_Vietnam_Pro({
  subsets: ["vietnamese", "latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
  variable: "--font-be-vietnam",
});

const themeInit = `(function(){try{var v=localStorage.getItem("edumind-theme");if(v!=="dark"&&v!=="light"&&v!=="system")v="system";var d=v==="dark"||(v==="system"&&window.matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.classList.toggle("dark",d);document.documentElement.style.colorScheme=d?"dark":"light";}catch(e){var d=window.matchMedia("(prefers-color-scheme: dark)").matches;document.documentElement.classList.toggle("dark",d);}})();`;
import { AuthProvider } from "@/components/auth-provider";
import { SiteShell } from "@/components/site-shell";

export const metadata: Metadata = {
  title: "EduMind AI | Học tập từ tài liệu PDF",
  description: "EduMind AI - quản lý tài liệu và xem kết quả xử lý PDF",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi" className={beVietnam.variable} suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: themeInit }} /></head>
      <body>
        {/* Provider dùng HttpOnly session cookie; tải lại trang sẽ tự khôi phục tài khoản. */}
        <AuthProvider><SiteShell>{children}</SiteShell></AuthProvider>
      </body>
    </html>
  );
}
