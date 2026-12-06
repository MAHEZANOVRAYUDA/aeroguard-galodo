/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        posko: {
          bg: "#0B1220",
          surface: "#111B2E",
          border: "#1E2D45",
        },
        sunlight: {
          bg: "#F8FAFC",
          surface: "#FFFFFF",
          border: "#CBD5E1",
        },
        tealaction: {
          DEFAULT: "#0F766E",
          hover: "#115E59",
        },
        hazard: {
          flood: "#EA580C",
          landslide: "#DC2626",
          debris: "#9333EA",
          structure: "#EAB308",
          water: "#0284C7",
          verified: "#15803D",
        },
      },
    },
  },
  plugins: [],
};
