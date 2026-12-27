// Vercel settings. Set two environment variables in the Vercel project (never here, the repository is public):
//   API_URL       the public address of the API, like https://something.up.railway.app
//   PROXY_SECRET  the same long random value as on the API
//
// The browser only talks to this site and Vercel passes /api on, so the sign-in cookie stays first-party.

const api = (process.env.API_URL ?? '').trim().replace(/\/+$/, '')
if (!/^https:\/\/[^/]+$/.test(api)) throw new Error('Set API_URL to the https address of the API, without a path')
if ((process.env.PROXY_SECRET ?? '').length < 32) throw new Error('Set PROXY_SECRET to at least 32 characters')

export const config = {
  framework: 'vite',
  routes: [
    {
      src: '/(.*)',
      headers: {
        'Strict-Transport-Security': 'max-age=31536000; includeSubDomains',
        'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'DENY',
        'Referrer-Policy': 'no-referrer',
        'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
      },
      continue: true,
    },
    {
      src: '/api/(.*)',
      dest: `${api}/api/$1`,
      transforms: [
        // Read when a request arrives, so the value is not written into the build.
        { type: 'request.headers', op: 'set', target: { key: 'x-healix-proxy' }, args: '$PROXY_SECRET', env: ['PROXY_SECRET'] },
      ],
    },
    { src: '/assets/(.*)', headers: { 'Cache-Control': 'public, max-age=31536000, immutable' }, continue: true },
    { handle: 'filesystem' },
    { src: '/assets/(.*)', status: 404 },
    { src: '/(.*)', dest: '/index.html' }, // pages like /login exist only inside the app
  ],
}
