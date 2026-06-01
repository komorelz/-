import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api/shop': 'http://localhost:8001',
      '/chat': 'http://localhost:8000',
      '/conversations': 'http://localhost:8000',
      '/health': 'http://localhost:8000',
    },
  },
})
