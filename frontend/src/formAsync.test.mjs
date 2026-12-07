import { test } from 'node:test'
import assert from 'node:assert/strict'
import { bounded } from './formAsync.js'

test('late camera permission is disposed after startup timeout', async () => {
  let grant
  const pending = new Promise(resolve => { grant = resolve })
  let stopped = false
  await assert.rejects(bounded(() => pending, 1, stream => stream.stop()), /Timed out/)
  grant({ stop: () => { stopped = true } })
  await pending
  await Promise.resolve()
  assert.equal(stopped, true)
})

test('successful startup retains the resource', async () => {
  let disposed = false
  const value = await bounded(async () => ({ id: 1 }), 100, () => { disposed = true })
  assert.equal(value.id, 1)
  assert.equal(disposed, false)
})
