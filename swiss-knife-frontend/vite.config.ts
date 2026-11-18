import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const { BACKEND_URL = 'http://127.0.0.1:8000' } = loadEnv(mode, '.', '')
  const proxy = Object.fromEntries(
    ['/api/', '/healthz/'].map((path) => [path, { target: BACKEND_URL }]),
  )
  return {
    plugins: [vue()],
    server: { port: 5173, proxy },
    preview: { port: 4173, proxy },
  }
})
