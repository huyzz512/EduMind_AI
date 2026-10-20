"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, SESSION_AUTH_MARKER } from "@/lib/api";
import type { User } from "@/lib/types";

type AuthContextValue = {
  user: User | null;
  token: string | null; // compatibility for existing protected feature components
  initializing: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // The SESSION_AUTH_MARKER is not a JWT. Real session JWT lives ONLY in
  // an HttpOnly, SameSite cookie set by FastAPI (not localStorage).
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [initializing, setInitializing] = useState(true);

  useEffect(() => {
    let active = true;
    // On every reload recover the user from the server-side validated cookie.
    api.me(SESSION_AUTH_MARKER).then((profile) => {
      if (active) { setUser(profile); setToken(SESSION_AUTH_MARKER); }
    }).catch(() => {
      if (active) { setUser(null); setToken(null); }
    }).finally(() => { if (active) setInitializing(false); });
    return () => { active = false; };
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const profile = await api.sessionLogin(email, password);
    setUser(profile);
    setToken(SESSION_AUTH_MARKER);
    setInitializing(false);
  }, []);

  const signOut = useCallback(() => {
    setUser(null);
    setToken(null);
    // Cookie is invalidated on the server response; this makes logout
    // persist across refresh (a network failure is surfaced in dev console).
    void api.sessionLogout().catch(() => {
      // Avoid exposing secrets or login inputs in client logs.
    });
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, token, initializing, signIn, signOut }),
    [user, token, initializing, signIn, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
