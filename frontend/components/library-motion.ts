"use client";
import { useReducedMotion } from "framer-motion";
import { useStudy } from "@/components/study-provider";

export function useLibraryMotion() {
  const systemReduced = useReducedMotion();
  const { preferences } = useStudy();
  return systemReduced !== false || preferences.lowBandwidth;
}
export const workspaceEase = [.22, 1, .36, 1] as const;
