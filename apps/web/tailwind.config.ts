import type { Config } from "tailwindcss";

export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: "#062b58",
        ink: "#10244a",
        teal: "#069b9b",
        canvas: "#f5f7fb"
      },
      boxShadow: {
        card: "0 8px 30px rgba(16, 36, 74, 0.08)"
      }
    }
  },
  plugins: []
} satisfies Config;

