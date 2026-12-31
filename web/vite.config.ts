import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  // FastAPI serves the build here, so that no UI path can shadow an API route.
  base: '/ui/',
  server: { proxy: { '/admin': 'http://localhost:8000' } },
  test: { environment: 'jsdom' },
})
