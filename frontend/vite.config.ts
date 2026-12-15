import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [vue()],
  server: { host: '127.0.0.1', port: Number(process.env.OLY_VITE_PORT ?? 5173), proxy: { '/api': process.env.OLY_API ?? 'http://127.0.0.1:8765' } },
  test: { environment: 'jsdom', include: ['src/**/*.spec.ts'] },
})
