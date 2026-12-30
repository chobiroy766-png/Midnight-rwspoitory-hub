export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['"Plus Jakarta Sans"', '-apple-system', 'BlinkMacSystemFont', 'Inter', 'system-ui', 'sans-serif'] },
      colors: {
        ink: { 950: '#04060B', 900: '#0A1020', 800: '#111A2E' },
        brand: { DEFAULT: '#0A84FF', orange: '#64D2FF', soft: '#8EC5FF' },
        danger: { DEFAULT: '#FF453A', soft: '#FF8A80' },
        gold: '#F1C45A',
        muted: '#8C95AB',
        st: { open: '#30D158', progress: '#FFD60A', completed: '#5E9BFF', closed: '#636B7E', booster: '#BF8CFF' },
      },
      boxShadow: { glass: 'inset 0 1px 0 rgba(255,255,255,0.08), 0 20px 40px -24px rgba(0,0,0,0.75)' },
      keyframes: {
        flash: { '0%': { boxShadow: '0 0 0 2px rgba(10,132,255,0.9)' }, '100%': { boxShadow: '0 0 0 0 rgba(10,132,255,0)' } },
        shimmer: { '100%': { transform: 'translateX(100%)' } },
        'slide-in': { from: { transform: 'translateX(100%)' }, to: { transform: 'translateX(0)' } },
        'fade-up': { from: { opacity: '0', transform: 'translateY(6px)' }, to: { opacity: '1', transform: 'none' } },
        drift: { '0%, 100%': { transform: 'translate3d(0,0,0) scale(1)' }, '50%': { transform: 'translate3d(3%, -2%, 0) scale(1.06)' } },
      },
      animation: {
        flash: 'flash 1.4s ease-out',
        shimmer: 'shimmer 1.6s infinite',
        'slide-in': 'slide-in .22s ease-out',
        'fade-up': 'fade-up .25s ease-out',
        drift: 'drift 22s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};
