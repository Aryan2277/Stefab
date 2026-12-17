import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The frontend defaults to the same-origin /api prefix. In development Vite
// proxies /api to the FastAPI backend; in production a reverse proxy
// (nginx/IIS) does the same, so no build-time host is required.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY_TARGET || 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
