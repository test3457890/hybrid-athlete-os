import { useEffect, useRef, useState } from 'react'
import { Capacitor } from '@capacitor/core'
import FormLab from './FormLab.jsx'
import ActivityImport from './ActivityImport.jsx'
import PrivacyCenter, { choices } from './PrivacyCenter.jsx'

const day = () => {
  const date = new Date()
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'),
    String(date.getDate()).padStart(2, '0')].join('-')
}

export default function Workspace({ api, user, onDeleted }) {
  const [section, setSection] = useState('training')
  const [privacy, setPrivacy] = useState(null)
  const voiceSession = useRef(null)
  const choiceRequest = useRef(0)
  const enabled = purpose => privacy?.[purpose]?.enabled === true
  const sectionPurpose = { nutrition: 'nutrition', readiness: 'readiness', squads: 'squads', coach: 'coach' }[section]
  const showSection = !sectionPurpose || enabled(sectionPurpose)

  async function reloadPrivacy() {
    const ticket = ++choiceRequest.current
    try {
      const next = await api('/api/privacy')
      if (ticket === choiceRequest.current) setPrivacy(next)
    } catch (error) {
      if (ticket === choiceRequest.current) setPrivacy(null)
      throw error
    }
  }

  useEffect(() => {
    const reload = () => reloadPrivacy().catch(() => {})
    reload()
    window.addEventListener('focus', reload)
    const interval = setInterval(reload, 15000)
    return () => {
      choiceRequest.current++
      window.removeEventListener('focus', reload)
      clearInterval(interval)
    }
  }, [])

  useEffect(() => {
    if (section !== 'coach' || !enabled('coach') || !enabled('voice')) return
    function cancelRecording() {
      const active = voiceSession.current
      voiceSession.current = null
      if (!active) return
      clearTimeout(active.timer)
      active.controller.abort()
      active.stream?.getTracks().forEach(track => track.stop())
      setRecording(false)
    }
    function onVisibility() { if (document.hidden) cancelRecording() }
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      cancelRecording()
    }
  }, [section, privacy?.coach?.revision, privacy?.voice?.revision, enabled('coach'), enabled('voice')])

  const [exercises, setExercises] = useState([])
  const [videos, setVideos] = useState([])
  const [templates, setTemplates] = useState({})
  const [workouts, setWorkouts] = useState([])
  const [squads, setSquads] = useState([])
  const [food, setFood] = useState([])
  const [presets, setPresets] = useState([])
  const [session, setSession] = useState(null)
  const [mode, setMode] = useState(user.active_mode)
  const [selectedExercise, setSelectedExercise] = useState('')
  const [weight, setWeight] = useState('0')
  const [reps, setReps] = useState('10')
  const [seconds, setSeconds] = useState(0)
  const [summary, setSummary] = useState(null)
  const [message, setMessage] = useState('')
  const [squadName, setSquadName] = useState('')
  const [squadInvite, setSquadInvite] = useState('')
  const [newInvite, setNewInvite] = useState('')
  const [selectedSquad, setSelectedSquad] = useState('')
  const [workoutSquad, setWorkoutSquad] = useState('')
  const squadRequest = useRef(0)
  const [squadFeed, setSquadFeed] = useState([])
  const [squadEvents, setSquadEvents] = useState([])
  const [squadLeaders, setSquadLeaders] = useState([])
  const [eventTitle, setEventTitle] = useState('')
  const [eventDate, setEventDate] = useState(day())
  const [eventCategory, setEventCategory] = useState('hike')
  const [groupGoal, setGroupGoal] = useState('')
  const [groupAnswer, setGroupAnswer] = useState('')
  const [ingredients, setIngredients] = useState('')
  const [meal, setMeal] = useState('')
  const [calories, setCalories] = useState('')
  const [eventType, setEventType] = useState('hike')
  const [duration, setDuration] = useState('120')
  const [isRuck, setIsRuck] = useState(false)
  const [plan, setPlan] = useState(null)
  const [weekly, setWeekly] = useState(null)
  const [dailyTarget, setDailyTarget] = useState('')
  const [proteinTarget, setProteinTarget] = useState('')
  const [garminKey, setGarminKey] = useState('')
  const [garminData, setGarminData] = useState(null)
  const [profile, setProfile] = useState(null)
  const [allergenText, setAllergenText] = useState('')
  const [energy, setEnergy] = useState('5')
  const [battery, setBattery] = useState('')
  const [rhr, setRhr] = useState('')
  const [readiness, setReadiness] = useState([])
  const [alert, setAlert] = useState(null)
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [recording, setRecording] = useState(false)
  const [scan, setScan] = useState(null)
  const [reviewMeal, setReviewMeal] = useState('')
  const [reviewIngredients, setReviewIngredients] = useState('')
  const [reviewCalories, setReviewCalories] = useState('')
  const [reviewFluid, setReviewFluid] = useState('')
  const [reviewProtein, setReviewProtein] = useState('')
  const [reviewCarbs, setReviewCarbs] = useState('')
  const [reviewFat, setReviewFat] = useState('')
  const [reviewedLabel, setReviewedLabel] = useState(false)
  const [generated, setGenerated] = useState(null)
  const [membership, setMembership] = useState(null)
  const [billingBusy, setBillingBusy] = useState(false)

  async function refresh() {
    try {
      const [e, v, w, s, f, r, t, p, own, memberPlan] = await Promise.all([
        api('/api/exercises'), api('/api/training/videos'), api('/api/workouts'),
        api('/api/squads'), api('/api/nutrition/food'), api('/api/readiness'), api('/api/training/templates'),
        api('/api/nutrition/presets'), api('/api/profile'), api('/api/plans'),
      ])
      setExercises(e); setVideos(v); setWorkouts(w); setSquads(s); setFood(f); setReadiness(r); setTemplates(t); setPresets(p)
      setProfile(own)
      setMembership(memberPlan)
      if (!selectedExercise && e.length) setSelectedExercise(String(e[0].id))
    } catch (error) { setMessage(error.message) }
  }
  useEffect(() => { refresh() }, [])
  useEffect(() => {
    window.addEventListener('athlete-offline-synced', refresh)
    return () => window.removeEventListener('athlete-offline-synced', refresh)
  }, [])
  useEffect(() => {
    if (!seconds) return
    const id = setInterval(() => setSeconds(s => Math.max(0, s - 1)), 1000)
    return () => clearInterval(id)
  }, [seconds > 0])

  async function action(work) {
    setMessage('')
    try { await work(); await refresh() }
    catch (error) { setMessage(error.message) }
  }
  async function openBilling(path, interval) {
    setMessage(''); setBillingBusy(true)
    try {
      const result = await api(path, { method: 'POST',
        ...(interval ? { body: JSON.stringify({ interval }) } : {}) })
      const destination = new URL(result.url)
      if (destination.protocol !== 'https:' ||
          !(destination.hostname === 'stripe.com' || destination.hostname.endsWith('.stripe.com'))) {
        throw new Error('Billing provider returned an unexpected address.')
      }
      window.location.assign(destination.href)
    } catch (error) { setMessage(error.message) }
    finally { setBillingBusy(false) }
  }
  function downloadText(filename, content, type) {
    const url = URL.createObjectURL(new Blob([content], { type }))
    const link = document.createElement('a')
    link.href = url; link.download = filename
    document.body.append(link)
    link.click(); link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  async function loadSquad(id) {
    const ticket = ++squadRequest.current
    setSelectedSquad(String(id))
    setSquadFeed([]); setSquadEvents([]); setSquadLeaders([])
    setGroupAnswer('')
    try {
      const [feed, events, leaders] = await Promise.all([
        api(`/api/squads/${id}/feed`), api(`/api/squads/${id}/events`),
        api(`/api/squads/${id}/leaderboard`),
      ])
      if (ticket === squadRequest.current) {
        setSquadFeed(feed); setSquadEvents(events); setSquadLeaders(leaders)
      }
    } catch (error) {
      if (ticket === squadRequest.current) setMessage(error.message)
    }
  }

  const videoFor = name => videos.find(v => v.exercise.toLowerCase() === name.toLowerCase())
  async function scanPhoto(event) {
    const file = event.target.files?.[0]
    if (!file || !enabled('photos')) return
    if (file.size > 8_000_000) { setMessage('Image must be under 8 MB.'); return }
    setScan(null)
    setReviewedLabel(false)
    await action(async () => {
      const image_base64 = await new Promise((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = () => resolve(String(reader.result).split(',')[1])
        reader.onerror = reject
        reader.readAsDataURL(file)
      })
      setScan(await api('/api/nutrition/photo-scan', {
        method: 'POST', body: JSON.stringify({ image_base64 }),
      }))
    })
  }
  async function recordQuestion() {
    if (!enabled('voice') || voiceSession.current) return
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setMessage('Microphone recording is unavailable in this browser.')
      return
    }
    setMessage('')
    const active = { controller: new AbortController() }
    voiceSession.current = active
    setRecording(true)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (voiceSession.current !== active) { stream.getTracks().forEach(track => track.stop()); return }
      active.stream = stream
      const chunks = []
      const recorder = new MediaRecorder(stream)
      recorder.ondataavailable = e => chunks.push(e.data)
      recorder.onstop = async () => {
        stream.getTracks().forEach(track => track.stop())
        if (voiceSession.current !== active) return
        try {
          const audio = new Blob(chunks, { type: recorder.mimeType })
          const transcript = await api('/api/voice/transcribe', {
            method: 'POST', headers: { 'Content-Type': audio.type }, body: audio, signal: active.controller.signal,
          })
          if (voiceSession.current === active) setQuestion(transcript.transcript)
        } catch (error) { if (voiceSession.current === active) setMessage(error.message) }
        finally {
          if (voiceSession.current === active) { voiceSession.current = null; setRecording(false) }
        }
      }
      recorder.start()
      active.timer = setTimeout(() => { if (recorder.state === 'recording') recorder.stop() }, 10000)
    } catch (error) {
      active.stream?.getTracks().forEach(track => track.stop())
      if (voiceSession.current === active) {
        voiceSession.current = null
        setMessage(error.message)
        setRecording(false)
      }
    }
  }
  return <div className="workspace mt-12">
    <nav aria-label="Workspace sections" className="workspace-nav mb-8 flex flex-wrap gap-2">
      {['training', 'nutrition', 'form lab', 'squads', 'readiness', 'coach', 'plans', 'settings', 'privacy center'].map(name =>
        <button key={name} onClick={() => setSection(name)}
          aria-current={section === name ? 'page' : undefined}
          className={`workspace-nav-item rounded-xl px-5 py-3 text-sm font-semibold capitalize ${section === name ? 'active bg-[#e5a74c] text-[#201a11]' : 'border border-[#504a3e] text-[#d5cbb9]'}`}>{name === 'squads' ? 'Team mode' : name}</button>)}
    </nav>
    {message && <p role="alert" className="mb-5 rounded-xl bg-[#49302b] p-4 text-[#ffd3bd]">{message}</p>}
    {section === 'privacy center' && <PrivacyCenter api={api} privacy={privacy} reload={reloadPrivacy} user={user} onDeleted={onDeleted} />}
    {!showSection && <section className="box">
      <h2 className="text-xl font-semibold">{choices[sectionPurpose][0]}</h2>
      <p className="my-3">{choices[sectionPurpose][1]}</p>
      <button className="btn" onClick={() => setSection('privacy center')}>Review choices in the Privacy Center</button>
    </section>}
    {section === 'form lab' && <FormLab canUpload={membership?.tier === 'pro'} />}
    {section === 'plans' && <section aria-label="Membership plans" className="plan-section">
      <div className="plan-heading"><div><p className="eyebrow">MEMBERSHIP</p><h2>Train on your terms.</h2>
        <p>Start free. Upgrade for more local coaching and on-device video review.</p></div>
        <span className="plan-current">Current plan: {membership?.tier || 'loading'}</span></div>
      <div className="plan-grid">
        <article className="plan-card"><span className="eyebrow">THE ESSENTIALS</span><h3>Free</h3><p className="plan-price">$0 <small>forever</small></p>
          <ul><li>Unlimited workout and food logs</li><li>Allergen checks and data backups</li><li>Live camera pose preview on device</li><li>10 local AI coach messages per week</li></ul>
          <p className="plan-footnote">{membership?.tier === 'free' ? 'Your current plan' : 'Included with Pro'}</p></article>
        <article className="plan-card featured"><span className="eyebrow">MORE ROOM TO GROW</span><h3>Pro</h3>
          <p className="plan-price">${membership?.suggested_price_usd?.monthly || '7.99'} <small>/ month suggested</small></p>
          <p className="plan-annual">Or ${membership?.suggested_price_usd?.yearly || '59.99'} / year suggested</p>
          <ul><li>Everything in Free</li><li>Unlimited local AI coach messages</li><li>Uploaded video form review on device</li></ul>
          {membership?.tier === 'pro' ? <>
            <p className="plan-footnote">Pro is active on this account.</p>
            {membership?.billing_available && !Capacitor.isNativePlatform() && <button className="btn" disabled={billingBusy}
              onClick={() => openBilling('/api/plans/portal')}>Manage billing</button>}
          </> : membership?.billing_available && !Capacitor.isNativePlatform() ? <div className="plan-actions">
            <button className="btn" disabled={billingBusy} onClick={() => openBilling('/api/plans/checkout', 'monthly')}>Choose monthly</button>
            <button className="quiet-button" disabled={billingBusy} onClick={() => openBilling('/api/plans/checkout', 'yearly')}>Choose yearly</button>
          </div> : <p className="plan-footnote">Subscriptions are coming soon. Prices are proposals until billing is connected.</p>}
        </article>
      </div>
      <p className="plan-disclosure">Coach uses Ollama on the configured training server. Form Lab needs pose assets from this app. Test web checkout sends Stripe an account reference and plan. Stripe handles the payment details. Live and native payments are unavailable.</p>
    </section>}
    {section === 'training' && <div className="grid gap-6 lg:grid-cols-2">
      <section className="box">
        <h2 className="text-2xl font-semibold">Training mode</h2>
        <p className="mt-2 text-sm text-[#bcb4a5]">Choose the plan that fits today’s equipment and schedule.</p>
        <select aria-label="Training mode" className="field" value={mode} onChange={e => setMode(e.target.value)}>
          <option value="full_week">Full week split</option><option value="crowded_gym">Crowded gym</option>
          <option value="travel">Travel / no equipment</option><option value="run_circuit">Pre/post run circuit</option>
        </select>
        <button className="btn mt-4" onClick={() => action(async () => {
          await api('/api/training/mode', { method: 'PUT', body: JSON.stringify({ mode }) })
          setMessage('Training mode saved.')
        })}>Save mode</button>
        <div className="mt-5 rounded-xl bg-[#171715] p-4 text-sm text-[#bcb4a5]">
          {Object.entries(templates[mode] || {}).map(([name, value]) =>
            <p className="mt-2" key={name}><span className="font-semibold text-[#e5a74c]">{name}:</span> {Array.isArray(value) ? value.join(' · ') : value}</p>)}
        </div>
        <h3 className="mt-9 text-lg font-semibold">Start a session</h3>
        {enabled('squads') && squads.length > 0 && <label className="mt-3 block text-sm">Train with
          <select className="field" value={workoutSquad} onChange={event => setWorkoutSquad(event.target.value)}>
            <option value="">Just me</option>
            {squads.map(squad => <option key={squad.id} value={squad.id}>{squad.name}</option>)}
          </select>
        </label>}
        {enabled('squads') && workoutSquad && <p className="mt-2 text-sm text-[#bcb4a5]">
          Squad members see your username, date and workout type once completed if you enable sharing in Team mode.
        </p>}
        <div className="mt-3 flex flex-wrap gap-2">
          {['upper', 'lower', 'core', 'cardio'].map(split =>
            <button key={split} className="rounded-lg border border-[#60523d] px-4 py-3 capitalize hover:bg-[#383123]"
              onClick={() => action(async () => {
                const squadId = enabled('squads') && workoutSquad ? Number(workoutSquad) : null
                const result = await api('/api/workouts', {
                  method: 'POST', body: JSON.stringify({ date: day(), split_type: split, squad_id: squadId }),
                })
                setSession(result.id); setSummary(null); setWorkoutSquad('')
              })}>{split}</button>)}
        </div>
      </section>
      <section className="box">
        <h2 className="text-2xl font-semibold">Active workout</h2>
        {session ? <>
          <p className="mt-2 text-sm text-[#bcb4a5]">Session #{session}. Completed sessions cannot be changed.</p>
          <select aria-label="Exercise" className="field" value={selectedExercise} onChange={e => setSelectedExercise(e.target.value)}>
            {exercises.map(e => <option key={e.id} value={e.id}>{e.name}</option>)}
          </select>
          <div className="mt-3 flex gap-3">
            <label className="w-1/2 text-sm">Weight<input className="field" type="number" min="0" value={weight} onChange={e => setWeight(e.target.value)} /></label>
            <label className="w-1/2 text-sm">Reps<input className="field" type="number" min="0" value={reps} onChange={e => setReps(e.target.value)} /></label>
          </div>
          <button className="btn mt-4" onClick={() => action(async () => {
            await api(`/api/workouts/${session}/sets`, { method: 'POST', body: JSON.stringify({
              exercise_id: Number(selectedExercise), weight: Number(weight), reps: Number(reps),
            }) })
            setSeconds(120); setMessage('Set saved. Rest timer started.')
          })}>Log set</button>
          <p className="mt-4 text-[#e5a74c]" aria-live="polite">Rest: {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}</p>
          <button className="mt-5 rounded-xl border border-[#e5a74c] px-4 py-3" onClick={() => action(async () => {
            const result = await api(`/api/workouts/${session}/complete`, { method: 'POST' })
            setSummary(result); setSession(null); setSeconds(0)
          })}>Complete workout</button>
        </> : <p className="mt-4 text-[#bcb4a5]">Start a session to log sets.</p>}
        {summary && <div className="mt-6 text-sm"><h3 className="font-semibold">Ups and downs</h3>
          {summary.volume_warning && <p className="text-[#e5a74c]">High volume: more than 12 exercises.</p>}
          {summary.deltas.map(d => <p key={d.exercise} className="mt-2">{d.exercise}: {d.previous ? `${d.volume_delta >= 0 ? '+' : ''}${d.volume_delta} volume, ${d.rep_delta >= 0 ? '+' : ''}${d.rep_delta} reps` : 'First logged session'}</p>)}
        </div>}
      </section>
      <section className="box lg:col-span-2"><h2 className="text-2xl font-semibold">Exercise library & demonstrations</h2>
        <p className="mt-2 text-sm text-[#bcb4a5]">External instructional videos are linked to their original publishers. Opening a link sends your visit to YouTube, which handles its own cookies and account activity.</p>
        <div className="mt-5 grid gap-3 md:grid-cols-2">
          {exercises.map(e => <div key={e.id} className="rounded-xl border border-[#504a3e] p-4">
            <p className="font-semibold">{e.name} <span className="text-sm font-normal text-[#bcb4a5]">· {e.category}</span></p>
            {e.equipment_notes && <p className="mt-1 text-sm text-[#bcb4a5]">{e.equipment_notes}</p>}
            {videoFor(e.name) && <a className="mt-3 inline-block text-sm text-[#e5a74c] underline" href={videoFor(e.name).url} target="_blank" rel="noopener noreferrer">{videoFor(e.name).title} · {videoFor(e.name).creator} ↗</a>}
            <button disabled={!enabled('visuals')} className="mt-3 block text-sm text-[#e5a74c] underline" onClick={() => action(async () => {
              const output = await api('/api/visuals', { method: 'POST', body: JSON.stringify({
                kind: 'exercise', prompt: `Illustration of ${e.name} exercise; neutral anatomical guide without labels`,
              }) })
              const blob = await api(`/api/visuals/${output.image_id}`, { asBlob: true })
              if (generated?.url) URL.revokeObjectURL(generated.url)
              setGenerated({ name: e.name, url: URL.createObjectURL(blob) })
            })}>Generate illustration locally</button>
          </div>)}
          {videos.filter(v => !exercises.some(e => e.name === v.exercise)).map(v =>
            <a key={v.exercise} className="rounded-xl border border-[#504a3e] p-4 text-[#e5a74c] underline" target="_blank" rel="noopener noreferrer" href={v.url}>{v.exercise}: {v.title} · {v.creator} ↗</a>)}
        </div>
        {generated && <div className="mt-6"><p className="mb-2 text-sm text-[#e5a74c]">Generated illustration · {generated.name}. Use a qualified instructor for technique feedback.</p>
          <img src={generated.url} alt={`Generated illustration for ${generated.name}`} className="max-w-sm rounded-xl" /></div>}
        <h3 className="mt-8 text-lg font-semibold">Recent sessions</h3>
        {workouts.slice(0, 5).map(w => <p key={w.id} className="mt-2 text-sm text-[#bcb4a5]">{w.date} · {w.split_type} · {w.completed_at ? 'Complete' : 'In progress'}{w.client_entry_id?.startsWith('wearable-') && w.notes ? ` · ${w.notes}` : ''}</p>)}
      </section>
    </div>}
    {section === 'nutrition' && showSection && <div className="grid gap-6 lg:grid-cols-2">
      <section className="box">
        <h2 className="text-2xl font-semibold">Food log</h2>
        <p className="mt-2 text-sm text-[#bcb4a5]">Read the full package label and cross-contact warning before logging. Text matching cannot confirm a food is safe.</p>
        <div className="mt-5 flex flex-wrap gap-2">
          {presets.map(p => <button type="button" key={p.id}
            onClick={() => { setMeal(p.name); setIngredients(p.ingredients_text); setCalories(p.calories ?? '') }}
            className="rounded-lg border border-[#60523d] px-3 py-2 text-sm hover:bg-[#383123]">{p.name}</button>)}
        </div>
        <form className="mt-5 space-y-4" onSubmit={e => { e.preventDefault(); action(async () => {
          await api('/api/nutrition/food', { method: 'POST', body: JSON.stringify({
            date: day(), meal_name: meal, ingredients, calories: Number(calories), label_checked: true,
          }) })
          setMeal(''); setIngredients(''); setCalories(''); setMessage('Meal saved.')
        }) }}>
          <label className="block text-sm">Meal name<input className="field" required value={meal} onChange={e => setMeal(e.target.value)} /></label>
          <label className="block text-sm">Full ingredients<input className="field" required value={ingredients} onChange={e => setIngredients(e.target.value)} /></label>
          <label className="block text-sm">Calories from label<input className="field" type="number" min="0" required value={calories} onChange={e => setCalories(e.target.value)} /></label>
          <label className="block text-sm"><input type="checkbox" required className="mr-2" />I checked the full ingredient label and cross-contact risks</label>
          <button className="btn">Save meal</button>
        </form>
        <h3 className="mt-8 font-semibold">Recent meals</h3>
        {food.slice(0, 5).map(f => <p className="mt-2 text-sm text-[#bcb4a5]" key={f.id}>{f.date} · {f.meal_name} · {f.calories} kcal</p>)}
        <h3 className="mt-8 font-semibold">Photo estimate</h3>
        <p className="mt-2 text-sm text-[#bcb4a5]">Local model required. Photos cannot establish ingredients or allergy safety.</p>
        <input disabled={!enabled('photos')} className="mt-4 block max-w-full text-sm" type="file" accept="image/png,image/jpeg" onChange={scanPhoto} />
        {scan && <div className="mt-4 rounded-xl bg-[#171715] p-4 text-sm">
          <p>Model suggests: {scan.items.join(', ') || 'Unknown'}.</p>
          <p>Estimated calories: {scan.estimated.calories_min ?? '?'}–{scan.estimated.calories_max ?? '?'}.</p>
          <p>Estimated fluid: {scan.estimated.fluid_ml ?? '?'} ml {Number.isFinite(Number(scan.estimated.fluid_ml)) && scan.estimated.fluid_ml != null ? `(${(Number(scan.estimated.fluid_ml) / 29.5735).toFixed(1)} fl oz)` : ''} · Protein {scan.estimated.protein_g ?? '?'} g · Carbs {scan.estimated.carbs_g ?? '?'} g · Fat {scan.estimated.fat_g ?? '?'} g.</p>
          <p className="mt-2 text-[#e5a74c]">Generated estimate only. Ingredients, allergens, calories, and macros are unverified. Enter the values you can verify from the package or recipe before logging.</p>
          <form className="mt-4 space-y-3" onSubmit={e => { e.preventDefault(); action(async () => {
            if (!reviewedLabel) throw new Error('Check the complete label and cross-contact risk before saving.')
            await api('/api/nutrition/food', { method: 'POST', body: JSON.stringify({
              date: day(), meal_name: reviewMeal, ingredients: reviewIngredients,
              calories: Number(reviewCalories), fluid_ml: Number(reviewFluid || 0),
              protein_g: Number(reviewProtein || 0), carbs_g: Number(reviewCarbs || 0), fat_g: Number(reviewFat || 0),
              label_checked: true,
            }) })
            setScan(null)
            setReviewMeal(''); setReviewIngredients(''); setReviewCalories(''); setReviewFluid('')
            setReviewProtein(''); setReviewCarbs(''); setReviewFat(''); setReviewedLabel(false)
          }) }}>
            <label className="block">Reviewed meal name<input className="field" required value={reviewMeal} onChange={e => setReviewMeal(e.target.value)} /></label>
            <label className="block">Full verified ingredients<input className="field" required value={reviewIngredients} onChange={e => setReviewIngredients(e.target.value)} /></label>
            <label className="block">Verified calories<input className="field" type="number" min="0" required value={reviewCalories} onChange={e => setReviewCalories(e.target.value)} /></label>
            <label className="block">Verified fluid (ml, optional)<input className="field" type="number" min="0" value={reviewFluid} onChange={e => setReviewFluid(e.target.value)} /></label>
            <div className="grid gap-3 sm:grid-cols-3">
              <label>Verified protein (g)<input className="field" type="number" min="0" value={reviewProtein} onChange={e => setReviewProtein(e.target.value)} /></label>
              <label>Verified carbs (g)<input className="field" type="number" min="0" value={reviewCarbs} onChange={e => setReviewCarbs(e.target.value)} /></label>
              <label>Verified fat (g)<input className="field" type="number" min="0" value={reviewFat} onChange={e => setReviewFat(e.target.value)} /></label>
            </div>
            <label className="block"><input type="checkbox" className="mr-2" checked={reviewedLabel} onChange={e => setReviewedLabel(e.target.checked)} />I checked the full ingredient label and cross-contact risks</label>
            <button className="btn">Save reviewed meal</button>
          </form>
        </div>}
      </section>
      <section className="box">
        <h2 className="text-2xl font-semibold">Event fueling planner</h2>
        <p className="mt-2 text-sm text-[#bcb4a5]">Starting ranges only. Adapt fluids and food to weather, tolerance, and your own needs.</p>
        <label className="mt-5 block text-sm">Event<input className="field" value={eventType} onChange={e => setEventType(e.target.value)} /></label>
        <label className="mt-4 block text-sm">Duration (minutes)<input className="field" type="number" min="10" max="1440" value={duration} onChange={e => setDuration(e.target.value)} /></label>
        <label className="mt-4 block text-sm"><input type="checkbox" className="mr-2" checked={isRuck} onChange={e => setIsRuck(e.target.checked)} />Ruck event</label>
        <button className="btn mt-5" onClick={() => action(async () => {
          const result = await api('/api/nutrition/fueling', { method: 'POST', body: JSON.stringify({
            event_date: day(), event_type: eventType, duration_mins: Number(duration), is_ruck: isRuck,
          }) }); setPlan(result.timeline)
        })}>Create plan</button>
        {plan && <div className="mt-6 space-y-3 rounded-xl bg-[#171715] p-5 text-sm">
          <p>Before: {plan.t_minus}</p><p>Start: {plan.start}</p>
          <p>During: {plan.intra_event}</p><p>Recovery: {plan.recovery}</p>
          <p>Water planning range: {plan.water_ml_per_hour_range.join('–')} ml/hour.</p>
          <p>{plan.garmin_alerts_text}</p><p className="text-[#e5a74c]">{plan.note}</p>
        </div>}
        <h3 className="mt-9 text-lg font-semibold">Weekly planning</h3>
        <p className="mt-2 text-sm text-[#bcb4a5]">Enter your own starting targets. Heavy training and event days get a planning increase, never a deficit.</p>
        <label className="mt-4 block text-sm">Daily starting calories<input className="field" type="number" min="1200" max="8000" value={dailyTarget} onChange={e => setDailyTarget(e.target.value)} /></label>
        <label className="mt-3 block text-sm">Daily starting protein (g)<input className="field" type="number" min="0" max="500" value={proteinTarget} onChange={e => setProteinTarget(e.target.value)} /></label>
        <button className="btn mt-4" onClick={() => action(async () => {
          await api('/api/nutrition/targets', { method: 'PUT', body: JSON.stringify({
            daily_calorie_target: Number(dailyTarget), daily_protein_target: Number(proteinTarget),
          }) })
          setWeekly(await api('/api/nutrition/week'))
        })}>Save and view week</button>
        {weekly && <div className="mt-5 text-sm text-[#bcb4a5]">
          {weekly.days.map(d => <p className="mt-2" key={d.date}>{d.date}: {d.classification.replace('_', ' ')} · {d.suggested_calories ?? 'Set a target'} kcal planning example</p>)}
        </div>}
      </section>
    </div>}
    {section === 'squads' && showSection && <div className="grid gap-6 lg:grid-cols-2">
      <section className="box">
        <h2 className="text-2xl font-semibold">Team mode</h2>
        <p className="mt-2 text-sm text-[#bcb4a5]">Create an invite-only squad, schedule training together and choose which squads can see your completed team sessions.</p>
        <label className="mt-5 block text-sm">New squad name<input className="field" value={squadName} onChange={e => setSquadName(e.target.value)} /></label>
        <button className="btn mt-4" onClick={() => action(async () => {
          const result = await api('/api/squads', { method: 'POST', body: JSON.stringify({ name: squadName }) })
          setNewInvite(result.invite_code); setSquadName('')
        })}>Create squad</button>
        {newInvite && <p className="mt-4 break-all rounded-xl bg-[#171715] p-4 text-sm">Private invite, one use within 24 hours: {newInvite}</p>}
        <label className="mt-8 block text-sm">Join with squad code<input className="field" value={squadInvite} onChange={e => setSquadInvite(e.target.value)} /></label>
        <button className="mt-4 rounded-xl border border-[#e5a74c] px-4 py-3" onClick={() => action(async () => {
          const joined = await api('/api/squads/join', {
            method: 'POST', body: JSON.stringify({ invite_code: squadInvite.trim() }),
          })
          setSquadInvite('')
          await loadSquad(joined.id)
        })}>Join squad</button>
      </section>
      <section className="box"><h2 className="text-2xl font-semibold">Your squads</h2>
        {squads.map(s => <div key={s.id} className="mt-5 rounded-xl border border-[#504a3e] p-4">
          <button className="font-semibold text-[#e5a74c] underline" onClick={() => loadSquad(s.id)}>{s.name}</button>
          {s.role === 'owner' && <button className="quiet-button ml-3" onClick={() => action(async () => {
            const result = await api(`/api/squads/${s.id}/invite`, { method: 'POST' })
            setNewInvite(result.invite_code)
          })}>Replace invite</button>}
          <label className="mt-3 block text-sm"><input type="checkbox" className="mr-2" checked={!!s.share_workouts_bool}
            onChange={e => {
              const shareWorkouts = e.target.checked
              action(async () => {
                await api(`/api/squads/${s.id}/sharing`, {
                  method: 'PUT', body: JSON.stringify({ share_workouts: shareWorkouts, share_streaks: !!s.share_streaks_bool }),
                })
                if (String(s.id) === selectedSquad) await loadSquad(s.id)
              })
            }} />Share completed team sessions</label>
        </div>)}
      </section>
      {selectedSquad && <section className="box lg:col-span-2">
        <h2 className="text-2xl font-semibold">Squad activity</h2>
        <div className="mt-5 grid gap-8 md:grid-cols-2">
          <div><h3 className="font-semibold">Shared workouts</h3>
            {squadFeed.map((entry, index) => <p key={index} className="mt-2 text-sm text-[#bcb4a5]">{entry.date} · {entry.username} · {entry.split_type}</p>)}
            <h3 className="mt-6 font-semibold">Weekly leaderboard</h3>
            {squadLeaders.map(entry => <p key={entry.username} className="mt-2 text-sm text-[#bcb4a5]">{entry.username}: {entry.completed_workouts} shared sessions</p>)}
          </div>
          <div><h3 className="font-semibold">Scheduled events</h3>
            {squadEvents.map(event => <p key={event.id} className="mt-2 text-sm text-[#bcb4a5]">{event.event_date} · {event.title} · {event.event_type}</p>)}
            <label className="mt-5 block text-sm">New event<input className="field" value={eventTitle} onChange={e => setEventTitle(e.target.value)} /></label>
            <label className="mt-3 block text-sm">Event date<input className="field" type="date" value={eventDate} onChange={e => setEventDate(e.target.value)} /></label>
            <label className="mt-3 block text-sm">Event type<select className="field" value={eventCategory} onChange={e => setEventCategory(e.target.value)}><option value="hike">Hike</option><option value="ruck">Ruck</option><option value="gym">Gym</option><option value="other">Other</option></select></label>
            <button className="btn mt-3" onClick={() => action(async () => {
              await api(`/api/squads/${selectedSquad}/events`, { method: 'POST', body: JSON.stringify({
                title: eventTitle, event_date: eventDate, event_type: eventCategory,
              }) })
              setEventTitle(''); await loadSquad(selectedSquad)
            })}>Schedule event</button>
          </div>
        </div>
        <h3 className="mt-8 font-semibold">Local group coach</h3>
        <p className="mt-2 text-sm text-[#bcb4a5]">Only opted-in workout counts are sent to the local model. This is a generated suggestion.</p>
        <label className="mt-4 block text-sm">Group goal<input className="field" value={groupGoal} onChange={e => setGroupGoal(e.target.value)} /></label>
        <button className="btn mt-4" onClick={() => action(async () => {
          const result = await api(`/api/squads/${selectedSquad}/coach`, {
            method: 'POST', body: JSON.stringify({ goal: groupGoal }),
          })
          setGroupAnswer(result.answer)
        })}>Generate group idea</button>
        {groupAnswer && <p className="mt-5 whitespace-pre-wrap rounded-xl bg-[#171715] p-4 text-sm">{groupAnswer}</p>}
      </section>}
    </div>}
    {section === 'readiness' && showSection && <div className="grid gap-6 lg:grid-cols-2">
      <section className="box">
        <h2 className="text-2xl font-semibold">Daily check-in</h2>
        <p className="mt-2 text-sm text-[#bcb4a5]">Manual values are private to your account. Alerts are planning cues, not a diagnosis.</p>
        <label className="mt-5 block text-sm">Energy (1–10)<input className="field" type="number" min="1" max="10" value={energy} onChange={e => setEnergy(e.target.value)} /></label>
        <label className="mt-4 block text-sm">Body Battery (optional)<input className="field" type="number" min="0" max="100" value={battery} onChange={e => setBattery(e.target.value)} /></label>
        <label className="mt-4 block text-sm">Resting heart rate (optional)<input className="field" type="number" min="30" max="220" value={rhr} onChange={e => setRhr(e.target.value)} /></label>
        <button className="btn mt-5" onClick={() => action(async () => {
          const result = await api('/api/readiness', { method: 'POST', body: JSON.stringify({
            date: day(), energy_1_to_10: Number(energy),
            body_battery: battery === '' ? null : Number(battery),
            rhr_7d: rhr === '' ? null : Number(rhr),
          }) }); setAlert(result)
        })}>Save check-in</button>
        {alert && <p className="mt-5 text-sm text-[#e5a74c]">{alert.alert_reasons.length ?
          'Recovery cue: consider lighter activity and sufficient food and fluids.' : 'Check-in saved.'}</p>}
      </section>
      <section className="box">
        <h2 className="text-2xl font-semibold">Recent check-ins</h2>
        {readiness.slice(0, 7).map(r => <p className="mt-3 text-sm text-[#bcb4a5]" key={r.id}>{r.date} · Energy {r.energy_1_to_10}/10 · {r.alert_status}</p>)}
        <h3 className="mt-9 font-semibold">Export your data</h3>
        <p className="mt-2 text-sm text-[#bcb4a5]">Exports contain private health records. Save them somewhere you trust.</p>
        <button className="btn mt-4" onClick={() => action(async () => {
          const data = await api('/api/export/backup')
          const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
          const url = URL.createObjectURL(blob)
          const link = document.createElement('a'); link.href = url; link.download = 'athlete-backup.json'
          link.click(); URL.revokeObjectURL(url)
        })}>Download JSON backup</button>
        <button className="mt-3 block rounded-xl border border-[#e5a74c] px-4 py-3 text-sm" onClick={() => action(async () => {
          const blob = await api('/api/export/archive.zip', { asBlob: true })
          const url = URL.createObjectURL(blob)
          const link = document.createElement('a'); link.href = url; link.download = 'athlete-archive.zip'
          link.click(); URL.revokeObjectURL(url)
        })}>Download backup with images</button>
        <h3 className="mt-8 font-semibold">Restore personal records</h3>
        <p className="mt-2 text-sm text-[#bcb4a5]">Choose a JSON backup from this app. Restore requires an account with no personal logs. It adds workouts, meals, check-ins, and coaching history; it does not restore photos, squads, account settings, or images. Check your allergy settings before importing.</p>
        <label className="mt-4 block text-sm">JSON backup file<input className="field" type="file" accept=".json,application/json" onChange={e => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (!file) return
          action(async () => {
            if (file.size > 5_000_000) throw new Error('Backup must be under 5 MB.')
            const result = await api('/api/import/personal-backup', { method: 'POST', body: await file.text() })
            setMessage(`Restored ${result.restored.workout_sessions} workouts and ${result.restored.readiness_logs} check-ins. ${result.skipped_photo_scans} photo scans skipped.`)
          })
        }} /></label>
        <h3 className="mt-8 font-semibold">Import check-ins from CSV</h3>
        <p className="mt-2 text-sm text-[#bcb4a5]">Columns: date, energy_1_to_10, and optional rhr_7d, body_battery, sleep_score. New rows are appended.</p>
        <input type="file" accept=".csv,text/csv" className="mt-4 block max-w-full text-sm" onChange={event => {
          const file = event.target.files?.[0]
          if (file) action(async () => {
            const result = await api('/api/readiness/import-csv', {
              method: 'POST', headers: { 'Content-Type': 'text/csv' }, body: await file.text(),
            })
            setMessage(`Imported ${result.imported} check-ins.`)
          })
        }} />
        {enabled('wearables') && <>
        <ActivityImport api={api} onSaved={refresh} />
        <h3 className="mt-8 font-semibold">Garmin Personal API preview</h3>
        <p className="mt-2 text-sm text-[#bcb4a5]">Your own Personal API key is used once to view today's raw data. The app does not save the key or automatically turn the response into a check-in.</p>
        <label className="mt-4 block text-sm">Personal API key<input className="field" type="password" autoComplete="off" value={garminKey} onChange={e => setGarminKey(e.target.value)} /></label>
        <button className="btn mt-4" onClick={() => action(async () => {
          try {
            const result = await api('/api/wearables/garmin/preview', {
              method: 'POST', body: JSON.stringify({ api_key: garminKey, date: day() }),
            })
            setGarminData(result.data)
          } finally { setGarminKey('') }
        })}>Preview my Garmin data</button>
        {garminData && <pre className="mt-4 max-h-64 overflow-auto rounded-xl bg-[#171715] p-4 text-xs">{JSON.stringify(garminData, null, 2)}</pre>}
        </>}
      </section>
    </div>}
    {section === 'coach' && showSection && <section className="box max-w-2xl">
      <h2 className="text-2xl font-semibold">Local coach</h2>
      <p className="mt-2 text-sm text-[#bcb4a5]">Your question goes to Ollama on the training server. Generated suggestions can be wrong. For injuries, allergy questions or medical advice, ask a qualified professional.</p>
      {enabled('voice') && <p className="mt-2 text-sm text-[#bcb4a5]">Dictate opens your microphone and sends a short recording to the training server. Speech playback sends the generated answer as text.</p>}
      <form className="mt-6 space-y-4" onSubmit={e => { e.preventDefault(); action(async () => {
        const result = await api('/api/coach/chat', { method: 'POST', body: JSON.stringify({ message: question }) })
        setAnswer(result.answer)
      }) }}>
        <label className="block text-sm">Ask about your training<textarea className="field min-h-28" value={question} onChange={e => setQuestion(e.target.value)} required /></label>
        <button className="btn">Ask local coach</button>
      </form>
      <button className="mt-4 rounded-xl border border-[#e5a74c] px-4 py-3 text-sm" onClick={recordQuestion}
        disabled={recording || !enabled('voice')}>{recording ? 'Recording for up to 10 seconds…' : 'Dictate question with local model'}</button>
      {answer && <div className="mt-7 whitespace-pre-wrap rounded-xl bg-[#171715] p-5 text-sm leading-7"><p className="mb-2 text-xs font-semibold uppercase text-[#e5a74c]">Generated response</p>{answer}</div>}
      {answer && enabled('voice') && <button className="mt-4 rounded-xl border border-[#e5a74c] px-4 py-3 text-sm"
        onClick={() => action(async () => {
          const audio = await api('/api/voice/speak', { method: 'POST', body: JSON.stringify({ text: answer.slice(0, 500) }), asBlob: true })
          const url = URL.createObjectURL(audio)
          const player = new Audio(url)
          player.onended = () => URL.revokeObjectURL(url)
          await player.play()
        })}>Speak answer locally</button>}
    </section>}
    {section === 'settings' && <section className="box max-w-2xl">
      <h2 className="text-2xl font-semibold">Account settings</h2>
      <p className="mt-3 text-sm text-[#bcb4a5]">Your blocked allergens: {profile?.blocked_allergens?.join(', ') || 'None listed'}</p>
      {user.role === 'member' && enabled('allergens') && <>
        <p className="mt-6 text-sm text-[#bcb4a5]">Replace your blocked allergen list. This changes future checks; review it carefully.</p>
        <label className="mt-4 block text-sm">Complete new list (comma separated)<input className="field" value={allergenText} onChange={e => setAllergenText(e.target.value)} /></label>
        <button className="btn mt-4" onClick={() => action(() => api('/api/profile/allergens', {
          method: 'PUT', body: JSON.stringify({
            blocked_allergens: allergenText.split(',').map(s => s.trim()).filter(Boolean), confirm: true,
          }),
        }))}>Replace blocked allergens</button>
      </>}
      <div className="mt-8 border-t border-[#4b584a] pt-7">
        <h3 className="text-lg font-semibold">Export local coach conversations</h3>
        <p className="mt-2 text-sm text-[#bcb4a5]">Download your own coaching exchanges for optional local fine-tuning. Generated answers may be wrong; review the private data and responses before using a training file. Workout and food logs remain in the separate account backup.</p>
        <div className="mt-4 flex flex-wrap gap-3">
          <button className="btn" onClick={() => action(async () => {
            const result = await api('/api/coach/export')
            downloadText('athlete-coach.jsonl', result.jsonl, 'application/x-ndjson')
          })}>Download coach JSONL</button>
          <button className="quiet-button" onClick={() => action(async () => {
            const result = await api('/api/coach/export')
            downloadText('athlete-Modelfile', result.modelfile, 'text/plain')
          })}>Download Ollama Modelfile</button>
        </div>
      </div>
      <p className="mt-7 text-sm text-[#bcb4a5]">Download or delete your records in the Privacy Center.</p>
    </section>}
  </div>
}
