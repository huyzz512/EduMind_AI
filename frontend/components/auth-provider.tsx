"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";

type AuthContextValue = {
  user: User | null;
  token: string | null;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // Token chi luu trong React RAM; KHONG localStorage hay sessionStorage.
  // Reload F5 => can dang nhap lai (han che cho MVP, xem README).
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [expiresAt, setExpiresAt] = useState<number | null>(null);

  const signOut = useCallback(() => {
    setToken(null);
    setUser(null);
    setExpiresAt(null);
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const response = await api.login(email, password);
    const profile = await api.me(response.access_token);
    setUser(profile);
    setToken(response.access_token);
    setExpiresAt(Date.now() + response.expires_in * 1000);
  }, []);

  useEffect(() => {
    if (expiresAt === null) return;
    const ms = expiresAt - Date.now();
    if (ms <= 0) {
      signOut();
      return;
    }
    // Don dep token khi het han trong khi trang dang mo.
    const timer = window.setTimeout(signOut, ms);
    return () => window.clearTimeout(timer);
  }, [expiresAt, signOut]);

  const value = useMemo<AuthContextValue>(
    () => ({ user, token, signIn, signOut }),
    [user, token, signIn, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
