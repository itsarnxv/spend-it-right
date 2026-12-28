export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Inter Variable"', "sans-serif"],
        display: ['"Space Grotesk Variable"', "sans-serif"],
        mono: ['"Space Mono"', "monospace"],
      },
      colors: {
        ink: "#000000",
        muted: "#000000",
        accent: "#B18CFE",
        pop: "#FFE14D",
        lavender: "#B18CFE",
        electric: "#8CEEFF",
        bubblegum: "#FF85E4",
        mint: "#7BF1A8",
        coral: "#FF6B6B",
        chalk: "#F4F4F5",
      },
    },
    borderRadius: { none: "0" },
    boxShadow: { none: "none", sm: "3px 3px 0 #000", md: "5px 5px 0 #000", lg: "8px 8px 0 #000" },
  },
};
