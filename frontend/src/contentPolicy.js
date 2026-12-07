import { apiUrl } from './apiUrl.js'

export function contentPolicy({ nativeBase = '', development = false } = {}) {
  const connections = ["'self'"]
  if (nativeBase) connections.push(new URL(apiUrl('/api/health', { native: true, base: nativeBase })).origin)
  if (development) connections.push('ws://127.0.0.1:5173', 'ws://localhost:5173')
  const scripts = ["'self'", "'wasm-unsafe-eval'"]
  if (development) scripts.push("'unsafe-inline'")
  return [
    "default-src 'self'",
    'connect-src ' + connections.join(' '),
    'script-src ' + scripts.join(' '),
    "img-src 'self' blob: data:",
    "media-src 'self' blob:",
    "style-src 'self' 'unsafe-inline'",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "frame-src 'none'",
    "form-action 'self'",
    "base-uri 'self'",
  ].join('; ')
}
