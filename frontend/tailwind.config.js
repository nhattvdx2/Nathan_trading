/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{html,ts}"],
  theme: {
    extend: {
      colors: {
        bg: "#0b0e12",
        surface: "#10151a",
        panel: "#151c24",
        border: "#29313b",
        text: "#eef1f4",
        muted: "#8e99a6",
        accent: "#d9ff5b",
        normal: "#4ed09a",
        warning: "#f2b84b",
        danger: "#ff6b68",
      },
      boxShadow: {
        glow: "0 0 0 3px rgb(217 255 91 / 12%)",
      },
    },
  },
  plugins: [],
};
