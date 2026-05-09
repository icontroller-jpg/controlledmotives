import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: '/',
  server: {
    proxy: {
      '^/api/.*': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '^/auth/.*': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/itunes-search': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/itunes-search/, '/api/itunes-search'),
      },
      '/genius-search': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/genius-search/, '/api/genius-search'),
      },
    },
  },
})