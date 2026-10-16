import type { Config } from "tailwindcss";

export default {
  content: ["./app/**/*.{js,ts,jsx,tsx,mdx}", "./components/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Arial", "Helvetica", "sans-serif"] },
      colors: { navy: "#102540", mint: "#19756e", canvas: "#f5f7fb" },
      boxShadow: { panel: "0 16px 42px rgba(14, 36, 66, .07)" },
    },
  },
  plugins: [],
} satisfies Config;
