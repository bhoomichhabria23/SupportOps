/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#182e4b',
        lagoon: '#20bfa9',
        iris: '#7160e8',
        coral: '#ff8b6a',
      },
    },
  },
  plugins: [],
}
