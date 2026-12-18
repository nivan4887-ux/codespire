/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#EEF1F6',
        surface: '#FFFFFF',
        subtle: '#F4F6FA',
        ink: '#17191F',
        muted: '#858B98',
        primary: '#111111',
        'primary-hover': '#262932',
        line: '#E7E9EE',
        accent: '#4263EB',
        'accent-soft': '#EEF2FE',
        success: '#21966B',
        'success-soft': '#EBF7F2',
        warning: '#D69A32',
        'warning-soft': '#FCF4E6',
        danger: '#C2414B',
        'danger-soft': '#FDEEEF',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'sans-serif'],
      },
      borderRadius: {
        card: '18px',
        panel: '16px',
        control: '12px',
      },
      boxShadow: {
        card: '0 1px 2px rgba(23, 25, 31, 0.04), 0 4px 16px rgba(23, 25, 31, 0.025)',
        popover: '0 8px 28px rgba(23, 25, 31, 0.08)',
      },
    },
  },
  plugins: [],
};
