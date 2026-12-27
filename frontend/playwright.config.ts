import { defineConfig } from '@playwright/test'

// Runs against the real API, worker and database, with mock Gemini and WhatsApp servers.
const python = process.platform === 'win32' ? '..\\.venv\\Scripts\\python' : '../.venv/bin/python'

export default defineConfig({
  testDir: 'e2e',
  timeout: 45_000,
  expect: { timeout: 10_000 },
  workers: 4,
  fullyParallel: true,
  reporter: 'list',
  use: { baseURL: 'http://localhost:3010', channel: process.env.E2E_CHANNEL ?? 'msedge', locale: 'en-GB', trace: 'retain-on-failure' },
  webServer: [
    { command: `${python} ../tests/stack.py --name e2e`, url: 'http://127.0.0.1:8010/api/health', reuseExistingServer: true, timeout: 60_000 },
    { command: 'npm run dev', url: 'http://localhost:3010', reuseExistingServer: true, env: { PORT: '3010', API_URL: 'http://127.0.0.1:8010', DEV_OUTBOX: '../dev_outbox/e2e' } },
  ],
})
