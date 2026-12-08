/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        /* Warm "paper + ink" neutrals (retro x modern, see docs/accessibility.md).
         * Same lightness steps as Tailwind's slate so every existing
         * text/background pair keeps its WCAG AA contrast. */
        slate: {
          50: "#F8F6F1",
          100: "#F0EDE6",
          200: "#E4DDC9",
          300: "#CCC1A4",
          400: "#9C9585",
          500: "#6C6656",
          600: "#514C3F",
          700: "#3B372E",
          800: "#2A2621",
          900: "#1A1815",
        },
        /* Brass/gold — the single accent of the camera-UI palette.
         * Dark ink text on brass-400/500 passes AA; never pair with white. */
        brass: {
          50: "#FBF6EA",
          100: "#F5E9CE",
          200: "#EBD49B",
          300: "#DFBE73",
          400: "#D2A94F",
          500: "#BE8F35",
          600: "#9E7429",
          700: "#7E5B22",
          800: "#63481E",
          900: "#513B1B",
        },
        /* Material tokens from the design reference */
        paper: "#EFE9DA", // beige sheet background
        charcoal: "#171512", // black-metal panels
        navy: "#1E2531", // dark navy weave
        white: "#FBF9F4", // warm off-white surfaces (overrides pure white)
      },
      fontFamily: {
        display: ["Oswald", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["'IBM Plex Mono'", "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};
