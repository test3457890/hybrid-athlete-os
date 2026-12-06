import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  use: { baseURL: 'http://127.0.0.1:5173', headless: true },
  webServer: [
    { command: 'cd ../backend && uvicorn app.main:app --host 127.0.0.1 --port 8000',
      url: 'http://127.0.0.1:8000/api/health', reuseExistingServer: !process.env.CI, timeout: 30000 },
    { command: 'npm run dev', url: 'http://127.0.0.1:5173',
      reuseExistingServer: !process.env.CI, timeout: 30000 },
  ],
})
