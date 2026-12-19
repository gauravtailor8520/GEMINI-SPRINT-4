/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      colors: {
        // Exact user palette
        coconut: "#e7ebf4",
        simplicity: "#ced1dc",
        mauve: "#b4a6a8",
        smoke: "#756b70",
        wood: "#534444",
        "cold-dark": "#133f4b",

        // Semantic mappings across overall app
        canvas: "#e7ebf4",
        mist: "#ced1dc",
        divider: "#ced1dc",
        "muted-icon": "#756b70",
        ink: "#133f4b",
        brand: "#133f4b",
        "brand-hover": "#0d2d36",
        periwinkle: "#b4a6a8",
        apricot: "#b4a6a8",
        coral: "#534444",
      },
    },
  },
  plugins: [],
};
