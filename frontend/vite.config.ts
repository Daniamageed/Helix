import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// أي طلب يبدأ بـ /api يروح للـ backend (FastAPI) على المنفذ 8000
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    host: true,
    proxy: {
      '/api': 'http://127.0.0.1:8002',
    },
  },
})
