/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{html,ts}"],
  theme: {
    extend: {
      colors: {
        bg: "#080a0d",
        surface: "#0f1319",
        panel: "#141922",
        border: "#252b36",
        text: "#eceff4",
        muted: "#8f98a7",
        accent: "#f97316",
        normal: "#4ed09a",
        warning: "#f2b84b",
        danger: "#ff6b68",
      },
      boxShadow: {
        glow: "0 0 0 3px rgb(249 115 22 / 16%)",
      },
    },
  },
  plugins: [],
};
