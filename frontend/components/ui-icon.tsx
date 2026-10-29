import type { SVGProps } from "react";

export type UiIconName =
  | "sparkles" | "file" | "upload" | "chart" | "search" | "book" | "layers"
  | "arrow-right" | "arrow-left" | "logout" | "check" | "clock" | "refresh"
  | "lock" | "brain" | "bolt" | "bookmark" | "graduation" | "play"
  | "chevron-right" | "chevron-down" | "shield" | "info" | "menu" | "x" | "user"
  | "grid" | "calendar" | "award" | "lightbulb" | "list" | "home"
  | "sun" | "moon" | "moon-star" | "bell";

const paths: Record<UiIconName, React.ReactNode> = {
  sun: <><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/></>,
  moon: <path d="M20.1 15.3A8 8 0 0 1 8.7 3.9a8 8 0 1 0 11.4 11.4Z"/>,
  "moon-star": <><path d="M20.15 15.25A8.5 8.5 0 0 1 8.75 3.85a8.5 8.5 0 1 0 11.4 11.4Z"/><path d="m16.8 2.1.7 2.1 2.1.7-2.1.7-.7 2.1-.7-2.1-2.1-.7 2.1-.7.7-2.1Z"/><path d="m21 9 .35 1.05 1.05.35-1.05.35L21 11.8l-.35-1.05-1.05-.35 1.05-.35L21 9Z"/></>,
  bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/></>,
  sparkles: <><path d="m12 3 1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3Z"/><path d="m19 17 .6 1.4L21 19l-1.4.6L19 21l-.6-1.4L17 19l1.4-.6L19 17ZM4 2l.5 1.5L6 4l-1.5.5L4 6l-.5-1.5L2 4l1.5-.5L4 2Z"/></>,
  file: <><path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9Z"/><path d="M13 2v7h7M8 13h8M8 17h6"/></>,
  upload: <><path d="M12 16V3m0 0L7 8m5-5 5 5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></>,
  chart: <><path d="M3 3v18h18M7 15l4-4 3 3 6-7"/></>,
  search: <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
  book: <><path d="M12 7v14M3 18V5a2 2 0 0 1 2-2h3a4 4 0 0 1 4 4 4 4 0 0 1 4-4h3a2 2 0 0 1 2 2v13h-5a4 4 0 0 0-4 3 4 4 0 0 0-4-3H3Z"/></>,
  layers: <><path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/></>,
  "arrow-right": <><path d="M4 12h16m-6-6 6 6-6 6"/></>,
  "arrow-left": <><path d="M20 12H4m6-6-6 6 6 6"/></>,
  logout: <><path d="M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5M14 7l5 5-5 5m5-5H9"/></>,
  check: <><path d="m4 12 5 5L20 6"/></>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  refresh: <><path d="M20 7V3l-4 4m4 0a8 8 0 1 0 1 7M4 17v4l4-4"/></>,
  lock: <><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></>,
  brain: <><path d="M12 5a4 4 0 0 0-7 2 4 4 0 0 0-1 7 4 4 0 0 0 4 6 4 4 0 0 0 4-2V5Zm0 0a4 4 0 0 1 7 2 4 4 0 0 1 1 7 4 4 0 0 1-4 6 4 4 0 0 1-4-2M8 11l3 2m5-2-3 2"/></>,
  bolt: <path d="m13 2-9 12h7l-1 8 10-13h-7V2Z"/>,
  bookmark: <path d="M6 3h12v18l-6-4-6 4V3Z"/>,
  graduation: <><path d="m2 9 10-5 10 5-10 5L2 9Zm4 2v5c4 3 8 3 12 0v-5M22 9v7"/></>,
  play: <path d="m8 5 11 7-11 7V5Z"/>,
  "chevron-right": <path d="m9 5 7 7-7 7"/>,
  "chevron-down": <path d="m5 9 7 7 7-7"/>,
  shield: <><path d="M12 2 4 5v7c0 5 3.4 8.5 8 10 4.6-1.5 8-5 8-10V5l-8-3Z"/><path d="m9 12 2 2 4-4"/></>,
  info: <><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8v.1"/></>,
  menu: <path d="M4 7h16M4 12h16M4 17h16"/>,
  x: <path d="M5 5l14 14M19 5 5 19"/>,
  user: <><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></>,
  grid: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18"/></>,
  award: <><circle cx="12" cy="9" r="6"/><path d="m8 15-2 7 6-3 6 3-2-7"/></>,
  lightbulb: <><path d="M9 18h6m-5 3h4M8 15a7 7 0 1 1 8 0l-1 3H9l-1-3Z"/></>,
  list: <><path d="M9 6h12M9 12h12M9 18h12M4 6h.01M4 12h.01M4 18h.01"/></>,
  home: <><path d="m3 10 9-7 9 7v11H3V10Z"/><path d="M9 21v-8h6v8"/></>,
};

export function UiIcon({ name, size = 20, ...rest }: SVGProps<SVGSVGElement> & { name: UiIconName; size?: number }) {
  return <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" {...rest}>{paths[name]}</svg>;
}
