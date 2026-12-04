/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // ألوان لوحات التحكم (من الصورة): من الأغمق للأفتح
        navy: {
          900: '#111522',
          800: '#1E263B',
          700: '#303D59',
          600: '#536684',
          400: '#98A9C4',
          100: '#DCE3EF',
        },
      },
    },
  },
  plugins: [],
}
