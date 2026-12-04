import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/auth': 'http://127.0.0.1:8001',
      '/devices': 'http://127.0.0.1:8001',
      '/analytics': 'http://127.0.0.1:8001',
    },
  },
})
