import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

export default defineConfig({
  testDir: './tests/e2e',
  outputDir: process.env.CAPTURE_DEDUCTION === '1' ? './test-results/capture' : './test-results',
  fullyParallel: false,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:3100',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: process.env.CAPTURE_DEDUCTION === '1' ? { mode: 'on', size: { width: 1440, height: 900 } } : 'off',
  },
  webServer: [
    {
      command: 'node tests/start-backend.mjs',
      url: 'http://127.0.0.1:8100/api/health',
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 3100 --strictPort --bypass-lock',
      cwd: fileURLToPath(new URL('.', import.meta.url)),
      env: { DARKLINE_API_TARGET: 'http://127.0.0.1:8100' },
      url: 'http://127.0.0.1:3100',
      reuseExistingServer: false,
    },
  ],
})
