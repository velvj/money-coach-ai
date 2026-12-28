import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

// ARCHITECTURE section 9: one origin in development (the dev proxy makes the API same-origin).
// Security (section 3.4): the dev server listens on 127.0.0.1 only. Never use --host or server.host.
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  define: {
    // PRD SR4. Only this one value is read from the project's .env: the other lines there are secrets, and
    // everything in a frontend build is public.
    'import.meta.env.VITE_SUPPORT_EMAIL': JSON.stringify(loadEnv(mode, '..', 'SUPPORT_EMAIL').SUPPORT_EMAIL ?? ''),
  },
  test: { environment: 'jsdom', setupFiles: './src/test/setup.ts', include: ['src/**/*.test.{ts,tsx}'] },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
    },
    headers: {
      'X-Content-Type-Options': 'nosniff',
      'Content-Security-Policy': "frame-ancestors 'none'",
    },
  },
}))
