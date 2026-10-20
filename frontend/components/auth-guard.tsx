"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";

export function AuthGuard({ children }: { children: React.ReactNode }) {
  const { token, initializing } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!initializing && !token) router.replace("/login");
  }, [router, token, initializing]);

  if (initializing) return <div className="panel mx-auto mt-16 max-w-lg text-center">Đang khôi phục phiên đăng nhập...</div>;

  if (!token) {
    return <div className="panel mx-auto mt-16 max-w-lg text-center">Vui lòng đăng nhập để xem tài liệu.</div>;
  }
  return <>{children}</>;
}
