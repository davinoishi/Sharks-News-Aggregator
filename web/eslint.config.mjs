import nextVitals from 'eslint-config-next/core-web-vitals';

const config = [
  ...nextVitals,
  // New in the Next 16 rule set. The feed and admin pages load data in effects on
  // purpose; a warning until somebody rewrites them, so lint still catches the rest.
  { rules: { 'react-hooks/set-state-in-effect': 'warn' } },
  { ignores: ['.next/**', 'node_modules/**', 'next-env.d.ts'] },
];

export default config;
