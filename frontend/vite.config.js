import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { VitePWA } from 'vite-plugin-pwa'
import { contentPolicy } from './src/contentPolicy.js'

function enforceContentPolicy(development) {
  const nativeBase = process.env.VITE_NATIVE_BUILD === '1' ? process.env.VITE_API_BASE_URL : ''
  return {
    name: 'athlete-content-policy',
    transformIndexHtml: {
      order: 'pre',
      handler: () => [{
        tag: 'meta',
        attrs: { 'http-equiv': 'Content-Security-Policy', content: contentPolicy({ nativeBase, development }) },
        injectTo: 'head-prepend',
      }],
    },
  }
}

export default defineConfig(({ command }) => ({
  plugins: [enforceContentPolicy(command === 'serve'), react(), tailwindcss(), ...(process.env.VITE_NATIVE_BUILD === '1' ? [] : [VitePWA({
    registerType: 'prompt',
    manifest: {
      name: 'Hybrid Athlete OS',
      short_name: 'Athlete OS',
      start_url: '/',
      display: 'standalone',
      background_color: '#171715',
      theme_color: '#e5a74c',
      icons: [
        { src: '/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any maskable' },
        { src: '/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any maskable' },
        { src: '/icon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' },
      ],
    },
    workbox: {
      navigateFallback: '/index.html',
      navigateFallbackDenylist: [/^\/api\//, /^\/pose\//],
      globIgnores: ['**/node_modules/**/*', 'pose/**'],
      runtimeCaching: [],
    },
  })])],
  server: {
    proxy: { '/api': process.env.VITE_API_PROXY || 'http://127.0.0.1:8000' },
  },
}))
