import test from 'node:test'
import assert from 'node:assert/strict'
import { contentPolicy } from './contentPolicy.js'

test('web restricts outbound requests to the app origin', () => {
  assert.ok(contentPolicy().split('; ').includes("connect-src 'self'"))
})

test('native allows only the configured HTTPS API in addition to app assets', () => {
  assert.ok(contentPolicy({ nativeBase: 'https://training.example' }).split('; ')
    .includes("connect-src 'self' https://training.example"))
  assert.throws(() => contentPolicy({ nativeBase: 'https://training.example/; *' }))
})
