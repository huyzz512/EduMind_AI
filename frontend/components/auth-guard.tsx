"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";

export function AuthGuard({ children }: { children: React.ReactNode }) {
  const { token } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!token) router.replace("/login");
  }, [router, token]);

  if (!token) {
    return <div className="panel mx-auto mt-16 max-w-lg text-center">Vui lòng đăng nhập để xem tài liệu.</div>;
  }
  return <>{children}</>;
}
