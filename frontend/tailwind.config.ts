import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#F7F6F2",
        surface: "#FFFFFF",
        stone: "#EFEDE7",
        ink: "#141514",
        graphite: "#52524E",
        ash: "#8A8A84",
        rule: "#E2DFD7",
        forest: {
          DEFAULT: "#1B4332",
          soft: "#2D6A4F",
          tint: "#ECF3EF",
        },
        ochre: {
          DEFAULT: "#B45309",
          tint: "#FEF3C7",
        },
        crimson: {
          DEFAULT: "#991B1B",
          tint: "#FEE2E2",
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
