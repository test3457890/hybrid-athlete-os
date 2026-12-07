import { test } from 'node:test'
import assert from 'node:assert/strict'
import { apiUrl } from './apiUrl.js'

test('web requests use same origin; native requires an HTTPS server', () => {
  assert.equal(apiUrl('/api/health'), '/api/health')
  assert.equal(apiUrl('/api/health', { native: true, base: 'https://train.example' }),
    'https://train.example/api/health')
  assert.throws(() => apiUrl('/api/auth/login', { native: true }), /HTTPS API address/)
})

test('reject cleartext, embedded credentials, paths, and non-API URLs', () => {
  for (const base of ['http://train.example', 'https://user:secret@train.example',
    'https://train.example/path', 'https://train.example/?token=secret']) {
    assert.throws(() => apiUrl('/api/health', { base }), /HTTPS origin/)
  }
  assert.throws(() => apiUrl('//another.example/api/health'), /Invalid API path/)
  assert.throws(() => apiUrl('/private'), /Invalid API path/)
})
