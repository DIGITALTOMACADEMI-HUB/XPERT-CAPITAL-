/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: { brand: { DEFAULT: '#10b981', dark: '#059669' }, navy: { 900: '#070d1a', 800: '#0d1730', 700: '#16233f' } },
    },
  },
  plugins: [],
}
