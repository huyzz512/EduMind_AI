export type StudyPreferences = { dyslexia: boolean; contrast: boolean; lowBandwidth: boolean };
export const DEFAULT_PREFERENCES: StudyPreferences = { dyslexia: false, contrast: false, lowBandwidth: false };
export const PREFERENCES_KEY = "edumind:display:v1";

export function parsePreferences(raw: string | null): StudyPreferences {
  try {
    const value = JSON.parse(raw || "{}");
    return { dyslexia: value?.dyslexia === true, contrast: value?.contrast === true, lowBandwidth: value?.lowBandwidth === true };
  } catch { return { ...DEFAULT_PREFERENCES }; }
}

export function dataSaving(): boolean {
  return typeof document !== "undefined" && document.documentElement.dataset.lowBandwidth === "true";
}
