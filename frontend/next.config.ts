import type { NextConfig } from 'next';

const backend = process.env.LUMENOS_BACKEND_URL ?? 'http://127.0.0.1:8400';

const config: NextConfig = {
  output: process.env.NEXT_OUTPUT === 'standalone' ? 'standalone' : undefined,
  poweredByHeader: false,
  // The browser only ever talks to this origin, so the session cookie stays first-party.
  rewrites: async () => [{ source: '/api/:path*', destination: `${backend}/api/:path*` }],
  headers: async () => [
    {
      source: '/:path*',
      headers: [
        { key: 'X-Frame-Options', value: 'DENY' },
        { key: 'X-Content-Type-Options', value: 'nosniff' },
        { key: 'Referrer-Policy', value: 'same-origin' },
      ],
    },
  ],
};

export default config;
