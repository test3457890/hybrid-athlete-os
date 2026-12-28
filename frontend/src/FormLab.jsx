import { useEffect, useRef, useState } from 'react'
import { evaluatePose, newRepState, advanceRep, summarizeMovementSession } from './formMetrics.js'
import { bounded } from './formAsync.js'

const WASM_URL = '/pose/wasm'
const MODEL_URL = '/pose/pose_landmarker_lite.task'

export default function FormLab({ canUpload = false }) {
  const video = useRef(null)
  const canvas = useRef(null)
  const resource = useRef({ model: null, stream: null, url: null, frame: 0, generation: 0,
    lastTime: -1, reps: newRepState() })
  const [source, setSource] = useState('none')
  const [exercise, setExercise] = useState('squat')
  const selectedExercise = useRef('squat')
  const [status, setStatus] = useState('Choose a camera or a video to begin.')
  const [feedback, setFeedback] = useState(null)
  const [reps, setReps] = useState(newRepState)

  function resetAnalysis() {
    resource.current.reps = newRepState()
    resource.current.lastTime = -1
    setReps(resource.current.reps)
    setFeedback(null)
  }

  function stop() {
    const current = resource.current
    current.generation++
    cancelAnimationFrame(current.frame)
    current.stream?.getTracks().forEach(track => track.stop())
    if (current.url) URL.revokeObjectURL(current.url)
    current.model?.close()
    current.model = null; current.stream = null; current.url = null; current.startingCamera = false
    resetAnalysis()
    if (video.current) {
      video.current.pause()
      video.current.srcObject = null
      video.current.removeAttribute('src')
      video.current.load()
    }
    const surface = canvas.current
    surface?.getContext('2d')?.clearRect(0, 0, surface.width, surface.height)
    setSource('none')
  }

  useEffect(() => () => {
    const current = resource.current
    current.generation++
    cancelAnimationFrame(current.frame)
    current.stream?.getTracks().forEach(track => track.stop())
    if (current.url) URL.revokeObjectURL(current.url)
    current.model?.close()
  }, [])

  useEffect(() => {
    const onBackground = () => {
      if (document.hidden && (resource.current.stream || resource.current.startingCamera)) {
        stop()
        setStatus('Camera stopped when the app moved to the background.')
      }
    }
    document.addEventListener('visibilitychange', onBackground)
    return () => document.removeEventListener('visibilitychange', onBackground)
  }, [])

  async function loadModel() {
    const { FilesetResolver, PoseLandmarker } = await import('@mediapipe/tasks-vision')
    const wasm = await FilesetResolver.forVisionTasks(WASM_URL)
    const model = await PoseLandmarker.createFromOptions(wasm, {
      baseOptions: { modelAssetPath: MODEL_URL, delegate: 'CPU' },
      runningMode: 'VIDEO', numPoses: 1,
      minPoseDetectionConfidence: 0.6, minPosePresenceConfidence: 0.6,
    })
    return { model, PoseLandmarker }
  }

  function draw(landmarks, connections) {
    const surface = canvas.current
    const player = video.current
    if (!surface || !player?.videoWidth) return
    if (surface.width !== player.videoWidth || surface.height !== player.videoHeight) {
      surface.width = player.videoWidth; surface.height = player.videoHeight
    }
    const ctx = surface.getContext('2d')
    ctx.clearRect(0, 0, surface.width, surface.height)
    if (!landmarks) return
    ctx.lineWidth = Math.max(2, surface.width / 190)
    ctx.strokeStyle = '#f6c96c'
    for (const link of connections) {
      const a = landmarks[link.start], b = landmarks[link.end]
      if (!a || !b || (a.visibility ?? 1) < 0.6 || (b.visibility ?? 1) < 0.6) continue
      ctx.beginPath(); ctx.moveTo(a.x * surface.width, a.y * surface.height)
      ctx.lineTo(b.x * surface.width, b.y * surface.height); ctx.stroke()
    }
    ctx.fillStyle = '#ffffff'
    for (const point of landmarks) {
      if ((point.visibility ?? 1) < 0.6) continue
      ctx.beginPath(); ctx.arc(point.x * surface.width, point.y * surface.height,
        Math.max(2, surface.width / 230), 0, Math.PI * 2); ctx.fill()
    }
  }

  function loop(ticket, connections) {
    const current = resource.current
    if (ticket !== current.generation || !current.model) return
    const player = video.current
    if (player?.readyState >= 2 && !player.paused && player.currentTime !== current.lastTime) {
      current.lastTime = player.currentTime
      try {
        const results = current.model.detectForVideo(player, performance.now())
        const landmarks = results.landmarks?.[0]
        draw(landmarks, connections)
        const estimate = evaluatePose(landmarks, selectedExercise.current)
        current.reps = advanceRep(current.reps, estimate, selectedExercise.current, player.currentTime)
        setFeedback(estimate)
        setReps(current.reps)
      } catch { stop(); setStatus('Frame analysis stopped. Try another video or restart the camera.'); return }
    }
    current.frame = requestAnimationFrame(() => loop(ticket, connections))
  }

  async function startCamera() {
    stop()
    if (!navigator.mediaDevices?.getUserMedia) { setStatus('Camera access requires HTTPS or localhost and a supported browser.'); return }
    const ticket = resource.current.generation
    resource.current.startingCamera = true
    setStatus('Loading the pose model from this app…')
    try {
      const stream = await bounded(
        () => navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false }),
        20000, late => late.getTracks().forEach(track => track.stop()))
      if (ticket !== resource.current.generation) { stream.getTracks().forEach(track => track.stop()); return }
      resource.current.stream = stream
      const { model, PoseLandmarker } = await bounded(loadModel, 45000, late => late.model.close())
      if (ticket !== resource.current.generation) { model.close(); return }
      resource.current.model = model
      video.current.srcObject = stream
      await video.current.play()
      if (ticket !== resource.current.generation) return
      setSource('camera'); setStatus('Live camera analysis is running on this device.')
      loop(ticket, PoseLandmarker.POSE_CONNECTIONS)
    } catch { if (ticket !== resource.current.generation) return; stop(); setStatus('Camera or pose model unavailable. Check permissions and whether pose assets are installed. No video was uploaded.') }
  }

  async function startFile(file) {
    if (!file) return
    if (!canUpload) { setStatus('Uploaded video analysis is included with Pro.'); return }
    if (!file.type.startsWith('video/') || file.size > 100_000_000) {
      setStatus('Choose a supported video under 100 MB.'); return
    }
    stop()
    const ticket = resource.current.generation
    setStatus('Loading the pose model from this app…')
    try {
      const { model, PoseLandmarker } = await bounded(loadModel, 45000, late => late.model.close())
      if (ticket !== resource.current.generation) { model.close(); return }
      resource.current.model = model
      resource.current.url = URL.createObjectURL(file)
      video.current.src = resource.current.url
      video.current.load()
      setSource('file'); setStatus('Video remains on this device. Press play to analyze it.')
      loop(ticket, PoseLandmarker.POSE_CONNECTIONS)
    } catch { stop(); setStatus('Pose model unavailable. Connect once to download its files and try again.') }
  }

  return <section className="form-lab" aria-label="Form Lab">
    <div className="form-lab-intro">
      <div><p className="eyebrow">FORM LAB</p><h2>See your movement.</h2>
        <p>On-device pose tracking draws a skeleton and offers cautious, camera-based cues. It cannot verify safe technique or replace a coach.</p></div>
      <div className="form-lab-controls">
        <label>Movement<select className="field" value={exercise} onChange={event => {
          selectedExercise.current = event.target.value; setExercise(event.target.value)
          resetAnalysis()
        }}>
          <option value="squat">Squat</option><option value="pushup">Push-up</option><option value="lunge">Lunge</option>
        </select></label>
        <div className="form-lab-actions">
          <button type="button" className="btn" onClick={startCamera}>Start live camera</button>
          <label className="upload-control">{canUpload ? 'Analyze a video' : 'Video analysis · Pro'}
            <input type="file" accept="video/*" disabled={!canUpload} onChange={event => {
              startFile(event.target.files?.[0]); event.target.value = ''
            }} /></label>
          {source !== 'none' && <button type="button" className="quiet-button" onClick={() => { stop(); setStatus('Camera and video stopped.') }}>Stop & clear</button>}
        </div>
      </div>
    </div>
    <div className="form-lab-view">
      <div className={`form-video ${source === 'camera' ? 'mirrored' : ''}`}>
        <video ref={video} playsInline muted={source === 'camera'} controls={source === 'file'}
          onSeeked={() => { if (source === 'file') resetAnalysis() }}
          onEnded={() => { if (source === 'file') setStatus('Video finished. This summary covers observed frames only.') }}
          onError={() => { if (source === 'file' && resource.current.url) {
            stop(); setStatus('This device cannot decode the selected video.')
          } }}
          aria-label="Local form analysis video" />
        <canvas ref={canvas} aria-hidden="true" />
        {source === 'none' && <div className="form-placeholder">Camera or video preview will appear here.</div>}
      </div>
      <div className="form-readout" aria-live="polite"><span>POSE ESTIMATE</span>
        <strong>{feedback?.cue || status}</strong>
        {feedback && source === 'file' && <small>{status}</small>}
        {feedback?.angle != null && <p>Approximate {exercise === 'pushup' ? 'body line' : 'knee'} angle: {feedback.angle}°</p>}
        {(() => {
          const summary = summarizeMovementSession(reps, exercise)
          const exportSummary = () => {
            const blob = new Blob([JSON.stringify(summary, null, 2) + '\n'], { type: 'application/json' })
            const url = URL.createObjectURL(blob)
            const link = document.createElement('a')
            link.href = url
            link.download = `form-lab-${exercise}-summary.json`
            document.body.append(link)
            link.click()
            link.remove()
            setTimeout(() => URL.revokeObjectURL(url), 1000)
          }
          return <div className="form-reps">
            {source !== 'none' && <>
              <b>{reps.count}</b><span>observed full movement{reps.count === 1 ? '' : 's'}</span>
              <small>Visible frames: {reps.visibleFrames} / {reps.sampledFrames} · Partial and obscured reps may be missed.</small>
              <small>{summary.explanation}</small>
              {source === 'file' && <small>Seeking resets the count. Play the clip from the start for a continuous estimate.</small>}
              {source === 'file' && reps.events.length > 0 && <p>Observed at {reps.events.map(item => `${item.seconds}s`).join(' · ')}</p>}
            </>}
            <button type="button" className="quiet-button" disabled={reps.sampledFrames === 0} onClick={exportSummary}>
              Export movement summary (JSON)
            </button>
          </div>
        })()}
        <small>Side view, full body in frame, good light. Never rely on this estimate to judge pain, joint loading, or injury risk.</small>
      </div>
    </div>
    <p className="form-privacy">Camera frames and uploaded videos stay in your browser; they are never saved to the training server. The app loads its own copy of the pose model and WebAssembly when you start analysis.</p>
  </section>
}
