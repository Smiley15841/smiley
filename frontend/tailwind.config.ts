import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#070B14",
        surface: "#0D1526",
        stone: "#131E36",
        ink: "#E2E8F0",
        graphite: "#94A3B8",
        ash: "#64748B",
        rule: "#1E293B",
        forest: {
          DEFAULT: "#0891B2",
          soft: "#22D3EE",
          tint: "#0E293B",
        },
        ochre: {
          DEFAULT: "#E6C27A",
          tint: "#261E12",
        },
        crimson: {
          DEFAULT: "#F87171",
          tint: "#2B1519",
        },
      },
      fontFamily: {
        serif: ['"Newsreader"', "Georgia", "serif"],
        sans: ['"Inter"', "system-ui", "-apple-system", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
} satisfies Config;
