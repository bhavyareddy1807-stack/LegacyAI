/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          bg: '#F5F8FC',
          card: '#FFFFFF',
          border: '#E2EAF2',
          primary: '#4A8AB8',
          deep: '#344F91',
          cyan: '#83D6E5',
          text: '#26364B',
          muted: '#64748B',
        },
      },
    },
  },
  plugins: [],
};
