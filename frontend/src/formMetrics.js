// MediaPipe Pose Landmarker landmark indices. Geometry is an approximation from one 2D camera view.
const SIDES = [
  { shoulder: 11, elbow: 13, wrist: 15, hip: 23, knee: 25, ankle: 27 },
  { shoulder: 12, elbow: 14, wrist: 16, hip: 24, knee: 26, ankle: 28 },
]

export function angle(a, b, c) {
  if (![a, b, c].every(p => p && Number.isFinite(p.x) && Number.isFinite(p.y))) return null
  const u = { x: a.x - b.x, y: a.y - b.y }
  const v = { x: c.x - b.x, y: c.y - b.y }
  const size = Math.hypot(u.x, u.y) * Math.hypot(v.x, v.y)
  if (size < 1e-6) return null
  return Math.round(Math.acos(Math.max(-1, Math.min(1, (u.x * v.x + u.y * v.y) / size))) * 180 / Math.PI)
}

function visible(landmarks, indices) {
  return indices.every(i => landmarks[i] && (landmarks[i].visibility ?? 1) >= 0.6)
}

export function evaluatePose(landmarks, exercise) {
  if (!Array.isArray(landmarks) || landmarks.length < 29) {
    return { quality: 'low', cue: 'Move your full body into view.', angle: null }
  }
  const joints = exercise === 'pushup' ? ['shoulder', 'hip', 'ankle', 'elbow', 'wrist']
    : ['hip', 'knee', 'ankle']
  const side = SIDES.find(s => visible(landmarks, joints.map(key => s[key])))
  if (!side) return { quality: 'low', cue: 'Move the camera so your joints are visible from the side.', angle: null }
  if (exercise === 'pushup') {
    const line = angle(landmarks[side.shoulder], landmarks[side.hip], landmarks[side.ankle])
    const elbow = angle(landmarks[side.shoulder], landmarks[side.elbow], landmarks[side.wrist])
    if (line === null || elbow === null) return { quality: 'low', cue: 'Adjust the camera angle.', angle: null }
    return { quality: 'estimated', angle: line, secondaryAngle: elbow,
      cue: line < 155 ? 'Your trunk appears bent in this view. Consider a steadier body line.'
        : elbow < 105 ? 'Lower push-up position observed. Move within a comfortable range.'
          : 'Body line appears aligned in this view. Keep your movement controlled.' }
  }
  const knee = angle(landmarks[side.hip], landmarks[side.knee], landmarks[side.ankle])
  if (knee === null) return { quality: 'low', cue: 'Adjust the camera angle.', angle: null }
  return { quality: 'estimated', angle: knee,
    cue: knee < 115 ? `${exercise === 'lunge' ? 'Lunge' : 'Squat'} bend observed. Move within a comfortable range.`
      : knee > 155 ? 'Standing position observed. Start a controlled rep when ready.'
        : 'Mid-range bend observed. Keep the movement controlled.' }
}

// Counts only a visible low-to-high movement after an observed starting position.
// It does not decide whether any repetition was performed safely or correctly.
export function newRepState() {
  return { count: 0, phase: 'unready', candidate: null, stableFrames: 0,
    lastRepAt: -Infinity, sampledFrames: 0, visibleFrames: 0, events: [] }
}

export function advanceRep(state, feedback, exercise, seconds) {
  const next = { ...state, sampledFrames: state.sampledFrames + 1 }
  const measurement = exercise === 'pushup' ? feedback?.secondaryAngle : feedback?.angle
  if (feedback?.quality !== 'estimated' || !Number.isFinite(measurement)) {
    return { ...next, phase: 'unready', candidate: null, stableFrames: 0 }
  }
  next.visibleFrames++
  const position = measurement >= 155 ? 'high' : measurement <= (exercise === 'pushup' ? 105 : 115) ? 'low' : null
  if (!position) return { ...next, candidate: null, stableFrames: 0 }
  if (position === next.candidate) next.stableFrames++
  else { next.candidate = position; next.stableFrames = 1 }
  if (next.stableFrames < 2) return next
  if (next.phase === 'unready' && position === 'high') next.phase = 'high'
  else if (next.phase === 'high' && position === 'low') next.phase = 'low'
  else if (next.phase === 'low' && position === 'high') {
    next.phase = 'high'
    if (Number.isFinite(seconds) && seconds - next.lastRepAt >= 0.7) {
      next.count++
      next.lastRepAt = seconds
      next.events = [...next.events.slice(-19), { seconds: Math.round(seconds * 10) / 10, count: next.count }]
    }
  }
  return next
}
