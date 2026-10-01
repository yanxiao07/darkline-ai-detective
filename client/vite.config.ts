import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const rootDir = dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    dedupe: ['react', 'react-dom'],
    alias: {
      react: resolve(rootDir, 'node_modules/react'),
      'react/jsx-runtime': resolve(rootDir, 'node_modules/react/jsx-runtime.js'),
      'react/jsx-dev-runtime': resolve(rootDir, 'node_modules/react/jsx-dev-runtime.js'),
      'react-dom': resolve(rootDir, 'node_modules/react-dom'),
    },
  },
  server: {
    port: 3000,
    proxy: {
      '/api': process.env.DARKLINE_API_TARGET || 'http://localhost:8000',
      '/media': process.env.DARKLINE_API_TARGET || 'http://localhost:8000',
    },
  },
})
