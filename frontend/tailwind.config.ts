import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        wa: {
          teal: "#008069",
          "teal-dark": "#017561",
          "teal-soft": "#e7f5f2",
          canvas: "#efeae2",
          panel: "#f0f2f5",
          border: "#d1d7db",
          divider: "#e9edef",
          out: "#d9fdd3",
          ink: "#111b21",
          muted: "#54656f",
          subtle: "#667781",
          tick: "#53bdeb",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
