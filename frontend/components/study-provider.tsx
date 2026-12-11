"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { useAuth } from "@/components/auth-provider";
import { api, ApiError } from "@/lib/api";
import { documentIdFromPath, type EvidenceTarget } from "@/lib/reader-navigation";
import type { MasteryRecord } from "@/lib/types";
import { DEFAULT_PREFERENCES, parsePreferences, PREFERENCES_KEY, type StudyPreferences } from "@/lib/study-preferences";

type StudyContext = {
  documentId: string | null; focusMode: boolean; setFocusMode: (value: boolean) => void;
  evidence: EvidenceTarget | null; openEvidence: (target: EvidenceTarget) => void; closeEvidence: () => void;
  paletteOpen: boolean; setPaletteOpen: (value: boolean) => void;
  preferences: StudyPreferences; setPreference: (key: keyof StudyPreferences, value: boolean) => void;
  mastery: MasteryRecord[]; masteryError: boolean; masteryLoading: boolean; refreshMastery: () => Promise<void>;
};
const StudyContext = createContext<StudyContext | null>(null);

export function StudyProvider({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const documentId = documentIdFromPath(path);
  const { token, signOut } = useAuth();
  const [focusMode, setFocusMode] = useState(false);
  const [evidence, setEvidence] = useState<EvidenceTarget | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [preferences, setPreferences] = useState<StudyPreferences>(DEFAULT_PREFERENCES);
  useEffect(() => {
    const sync = () => { try { setPreferences(parsePreferences(localStorage.getItem(PREFERENCES_KEY))); } catch { /* Storage blocked. */ } };
    sync(); window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);
  useEffect(() => {
    const root = document.documentElement;
    root.dataset.dyslexia = String(preferences.dyslexia);
    root.dataset.contrast = String(preferences.contrast);
    root.dataset.lowBandwidth = String(preferences.lowBandwidth);
    window.dispatchEvent(new Event("edumind:display-changed"));
  }, [preferences]);
  const setPreference = useCallback((key: keyof StudyPreferences, enabled: boolean) => setPreferences(previous => {
    const next = { ...previous, [key]: enabled };
    try { localStorage.setItem(PREFERENCES_KEY, JSON.stringify(next)); } catch { /* Session preferences still work. */ }
    return next;
  }), []);
  const [mastery, setMastery] = useState<MasteryRecord[]>([]);
  const [masteryError, setMasteryError] = useState(false);
  const [masteryLoading, setMasteryLoading] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const refreshMastery = useCallback(async () => {
    controller.current?.abort();
    if (!token || !documentId) return;
    const request = new AbortController(); controller.current = request;
    setMasteryLoading(true); setMasteryError(false);
    try {
      const rows = await api.myMastery(token, request.signal);
      if (!request.signal.aborted) setMastery(rows);
    } catch (error) {
      if (request.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) signOut();
      else { setMastery([]); setMasteryError(true); }
    } finally { if (!request.signal.aborted) setMasteryLoading(false); }
  }, [token, documentId, signOut]);
  useEffect(() => {
    setMastery([]); setMasteryLoading(false); setMasteryError(false);
    void refreshMastery();
    return () => controller.current?.abort();
  }, [refreshMastery]);
  useEffect(() => { setEvidence(null); setPaletteOpen(false); }, [path, token]);
  useEffect(() => { if (!documentId || !token) setFocusMode(false); }, [documentId, token]);
  useEffect(() => {
    const keydown = (event: KeyboardEvent) => {
      if (!token || event.isComposing) return;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        // A source drawer owns Escape/focus until it is dismissed.
        if (!evidence) setPaletteOpen(open => !open);
      } else if (event.key === "Escape" && !document.querySelector("dialog[open]") && !event.defaultPrevented) {
        setFocusMode(false);
      }
    };
    window.addEventListener("keydown", keydown);
    return () => window.removeEventListener("keydown", keydown);
  }, [token, evidence]);
  const openEvidence = useCallback((target: EvidenceTarget) => {
    setPaletteOpen(false);
    setEvidence({ ...target, source: target.source ? { ...target.source, nonce: Date.now() } : undefined });
  }, []);
  const closeEvidence = useCallback(() => setEvidence(null), []);
  const value = useMemo(() => ({ documentId, focusMode, setFocusMode, evidence, openEvidence, closeEvidence,
    paletteOpen, setPaletteOpen, preferences, setPreference, mastery, masteryLoading, masteryError, refreshMastery }),
  [documentId, focusMode, evidence, openEvidence, closeEvidence, paletteOpen, preferences, setPreference, mastery, masteryLoading, masteryError, refreshMastery]);
  return <StudyContext.Provider value={value}>{children}</StudyContext.Provider>;
}

export function useStudy() {
  const context = useContext(StudyContext);
  if (!context) throw new Error("StudyProvider is required");
  return context;
}
