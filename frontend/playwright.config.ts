import { defineConfig } from '@playwright/test';

// Starts a throwaway backend with the labelled test fixture provider, so no key and no money is involved.
const backend = process.env.LUMENOS_BIN ?? '../backend/.venv/bin/lumenos';
const env = { LUMENOS_DATA_DIR: `/tmp/lumenos-e2e-${process.ppid}`, LUMENOS_ENABLE_FIXTURES: 'true', LUMENOS_WEB_ORIGIN: 'http://localhost:3199', LUMENOS_DATABASE_URL: '' };

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 60_000,
  use: {
    baseURL: 'http://localhost:3199', viewport: { width: 1440, height: 900 }, trace: 'retain-on-failure',
    launchOptions: { args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'], executablePath: process.env.CHROMIUM_PATH },
  },
  webServer: [
    { command: `${backend} migrate && ${backend} serve --port 8499`, url: 'http://127.0.0.1:8499/api/health', env },
    { command: 'npx next build && npx next start -p 3199', url: 'http://localhost:3199', env: { LUMENOS_BACKEND_URL: 'http://127.0.0.1:8499', NEXT_TELEMETRY_DISABLED: '1' }, timeout: 180_000 },
  ],
});
