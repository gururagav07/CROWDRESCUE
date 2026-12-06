/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        soc: {
          bg: "#050914",
          surface: "#0b1222",
          card: "#0f172a",
          border: "#1e293b",
          accent: "#06b6d4",
          blue: "#3b82f6",
        },
      },
    },
  },
  plugins: [],
};
