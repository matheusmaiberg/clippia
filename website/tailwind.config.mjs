/** @type {import('tailwindcss').Config} */
export default {
  content: ['./src/**/*.{astro,html,js,jsx,md,mdx,svelte,ts,tsx,vue}'],
  theme: {
    extend: {
      colors: {
        clippia: {
          bg: '#0b0d10',
          'bg-elevated': '#12161c',
          fg: '#e8eaed',
          'fg-muted': '#8b919a',
          accent: '#00d4aa',
          'accent-hover': '#00e8bb',
          border: '#232933',
          card: '#161b22',
        },
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
    },
  },
  darkMode: 'class',
};