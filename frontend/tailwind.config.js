/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        paper: '#F6F8F5',
        mist: '#E5EEE7',
        sage: { DEFAULT: '#6F927A', light: '#A9C3AE', deep: '#345846', dark: '#284637' },
        ink: { DEFAULT: '#7A5500', soft: '#876200' },
        line: '#E0E5E0',
        teal: { DEFAULT: '#3F7678', soft: '#E3EEEE' },
        clay: { DEFAULT: '#9A3B2E', soft: '#F8E9E5' },
        amber: { DEFAULT: '#7F5A12', soft: '#F8EFD9' },
      },
      fontFamily: {
        sans: ['"Figtree Variable"', '"IBM Plex Sans Arabic"', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
