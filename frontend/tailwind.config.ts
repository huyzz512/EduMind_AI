import type { Config } from "tailwindcss";

export default {
  darkMode: "class",
  content: ["./app/**/*.{js,ts,jsx,tsx,mdx}", "./components/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Be Vietnam Pro", "Inter", "Segoe UI", "system-ui", "sans-serif"] },
      colors: { navy: "#0f172a", mint: "#7c3aed", canvas: "#f8fafc" },
      boxShadow: { panel: "0 16px 42px rgba(14, 36, 66, .07)" },
    },
  },
  plugins: [],
} satisfies Config;
