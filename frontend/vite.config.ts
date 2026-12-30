import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': '/src' } },
  server: { port: 5173, proxy: { '/api': { target: 'http://127.0.0.1:9000', changeOrigin: false } } },
  build: { outDir: 'dist', chunkSizeWarningLimit: 900, target: 'es2022' },
})
