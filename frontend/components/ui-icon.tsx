import type { SVGProps } from "react";
import {
  Sparkles, FileText, Upload, ChartNoAxesCombined, Search, BookOpen, Layers,
  ArrowRight, ArrowLeft, LogOut, Check, Clock, RefreshCw, Lock, Brain, Zap,
  Bookmark, GraduationCap, Play, ChevronRight, ChevronDown, ShieldCheck, Info,
  Menu, X, User, LayoutGrid, Calendar, Award, Lightbulb, List, House, Sun, Moon,
  MoonStar, Bell, Focus, Share2,
} from "lucide-react";

const icons = {
  sparkles: Sparkles, file: FileText, upload: Upload, chart: ChartNoAxesCombined,
  search: Search, book: BookOpen, layers: Layers, "arrow-right": ArrowRight,
  "arrow-left": ArrowLeft, logout: LogOut, check: Check, clock: Clock,
  refresh: RefreshCw, lock: Lock, brain: Brain, bolt: Zap, bookmark: Bookmark,
  graduation: GraduationCap, play: Play, "chevron-right": ChevronRight,
  "chevron-down": ChevronDown, shield: ShieldCheck, info: Info, menu: Menu,
  x: X, user: User, grid: LayoutGrid, calendar: Calendar, award: Award,
  lightbulb: Lightbulb, list: List, home: House, sun: Sun, moon: Moon,
  "moon-star": MoonStar, bell: Bell, focus: Focus, share: Share2,
};
export type UiIconName = keyof typeof icons;

/** Retain the product API and decorative semantics, with static tree-shakable imports. */
export function UiIcon({ name, size = 20, ...rest }: SVGProps<SVGSVGElement> & { name: UiIconName; size?: number }) {
  const Icon = icons[name];
  return <Icon size={size} strokeWidth={1.8} aria-hidden="true" focusable="false" {...rest}/>;
}
