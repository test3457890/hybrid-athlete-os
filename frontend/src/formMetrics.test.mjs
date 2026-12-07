import { test } from 'node:test'
import assert from 'node:assert/strict'
import { angle, evaluatePose } from './formMetrics.js'

test('joint angle handles straight, bent, and missing landmarks', () => {
  assert.equal(angle({ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 2, y: 0 }), 180)
  assert.equal(angle({ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 1, y: 1 }), 90)
  assert.equal(angle(null, { x: 1, y: 0 }, { x: 1, y: 1 }), null)
})

test('squat feedback requires visible joints and distinguishes bend from standing', () => {
  const points = Array.from({ length: 33 }, () => ({ x: 0, y: 0, visibility: 0 }))
  assert.equal(evaluatePose(points, 'squat').quality, 'low')
  points[23] = { x: 0, y: 0, visibility: 1 }
  points[25] = { x: 1, y: 0, visibility: 1 }
  points[27] = { x: 1, y: 1, visibility: 1 }
  assert.equal(evaluatePose(points, 'squat').angle, 90)
  points[27] = { x: 2, y: 0, visibility: 1 }
  assert.equal(evaluatePose(points, 'squat').angle, 180)
})
