import type { Config } from "tailwindcss";

// Every semantic color reads the active CSS theme. New components do not need dark: overrides.
const token = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  darkMode: "class",
  content: ["./app/**/*.{js,ts,jsx,tsx,mdx}", "./components/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["var(--font-sans)", "system-ui", "sans-serif"] },
      colors: {
        bg: token("bg"), canvas: token("bg"),
        surface: { DEFAULT: token("surface"), 2: token("surface-2"), 3: token("surface-3") },
        fg: token("text"), muted: token("text-muted"), line: token("border"),
        primary: { DEFAULT: token("primary"), soft: token("primary-soft"), strong: token("primary-strong") },
        success: { DEFAULT: token("success"), soft: token("success-soft") },
        warning: { DEFAULT: token("warning"), soft: token("warning-soft") },
        danger: { DEFAULT: token("danger"), soft: token("danger-soft") },
        info: { DEFAULT: token("info"), soft: token("info-soft") },
        navy: token("text"), mint: token("primary"),
      },
      boxShadow: { panel: "var(--shadow-panel)" },
    },
  },
  plugins: [],
} satisfies Config;
