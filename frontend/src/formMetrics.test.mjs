import { test } from 'node:test'
import assert from 'node:assert/strict'
import { angle, evaluatePose, newRepState, advanceRep, summarizeMovementSession } from './formMetrics.js'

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

test('rep estimate needs a full stable visible down-up cycle and resets after occlusion', () => {
  let state = newRepState()
  const high = { quality: 'estimated', angle: 170, secondaryAngle: 165 }
  const low = { quality: 'estimated', angle: 90, secondaryAngle: 85 }
  const invisible = { quality: 'low', angle: null }
  const next = (feedback, second) => { state = advanceRep(state, feedback, 'squat', second) }
  next(low, 0); next(low, 0.1); next(high, 0.2); next(high, 0.3)
  next(low, 0.5); next(low, 0.6); next(high, 1); next(high, 1.1)
  assert.equal(state.count, 1)
  next(low, 1.3); next(low, 1.4); next(invisible, 1.5)
  next(high, 1.6); next(high, 1.7)
  assert.equal(state.count, 1)
  next(low, 1.8); next(low, 1.9); next(high, 2.3); next(high, 2.4)
  assert.equal(state.count, 2)
  assert.deepEqual(state.events.map(event => event.count), [1, 2])
  assert.equal(state.visibleFrames, state.sampledFrames - 1)
})

test('push-up count uses elbow bend and rejects single-frame jitter', () => {
  let state = newRepState()
  const measure = (angle, secondaryAngle, seconds) => {
    state = advanceRep(state, { quality: 'estimated', angle, secondaryAngle }, 'pushup', seconds)
  }
  measure(180, 170, 0); measure(180, 170, 0.1)
  measure(180, 90, 0.2); measure(180, 170, 0.3)
  assert.equal(state.count, 0)
  measure(180, 90, 0.5); measure(180, 90, 0.6)
  measure(180, 170, 1); measure(180, 170, 1.1)
  assert.equal(state.count, 1)
})

test('summarizeMovementSession reports completeness, neutral explanations, and non-diagnostic notice', () => {
  const empty = summarizeMovementSession(newRepState(), 'squat')
  assert.equal(empty.completeness, 'no-frames')
  assert.equal(empty.visibleRepEstimate, 0)
  assert.match(empty.estimateNotice, /Does not certify exercise form/i)

  const occluded = summarizeMovementSession({ count: 1, sampledFrames: 10, visibleFrames: 5, events: [{ seconds: 2.1, count: 1 }] }, 'lunge')
  assert.equal(occluded.completeness, 'partial-visibility')
  assert.equal(occluded.visibilityRatio, 0.5)
  assert.match(occluded.explanation, /50%/)

  const noneVisible = summarizeMovementSession({ count: 0, sampledFrames: 8, visibleFrames: 0, events: [] }, 'pushup')
  assert.equal(noneVisible.completeness, 'no-visible-landmarks')

  const observed = summarizeMovementSession({ count: 3, sampledFrames: 20, visibleFrames: 18, events: [] }, 'squat')
  assert.equal(observed.completeness, 'observed')
  assert.equal(observed.visibilityRatio, 0.9)
})
