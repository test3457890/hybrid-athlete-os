import { useEffect, useState } from 'react'

const DATABASE = 'athlete-offline-v1'
const STORE = 'checkins'
const MAX_AGE = 30 * 24 * 60 * 60 * 1000
const encode = new TextEncoder()
const decode = new TextDecoder()

function openStore() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1)
    request.onupgradeneeded = () => request.result.createObjectStore(STORE, { keyPath: 'id', autoIncrement: true })
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function records() {
  const db = await openStore()
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction(STORE, 'readwrite')
      const store = transaction.objectStore(STORE)
      const request = store.getAll()
      const keep = []
      request.onsuccess = () => {
        for (const row of request.result) {
          if (row.createdAt && row.createdAt <= Date.now() - MAX_AGE) store.delete(row.id)
          else keep.push(row)
        }
      }
      transaction.oncomplete = () => resolve(keep)
      transaction.onabort = () => reject(transaction.error)
    })
  } finally { db.close() }
}

async function add(record) {
  const db = await openStore()
  try {
    await new Promise((resolve, reject) => {
      const transaction = db.transaction(STORE, 'readwrite')
      transaction.objectStore(STORE).add(record)
      transaction.oncomplete = resolve
      transaction.onerror = () => reject(transaction.error)
    })
  } finally { db.close() }
}

async function remove(id) {
  const db = await openStore()
  try {
    await new Promise((resolve, reject) => {
      const transaction = db.transaction(STORE, 'readwrite')
      transaction.objectStore(STORE).delete(id)
      transaction.oncomplete = resolve
      transaction.onerror = () => reject(transaction.error)
    })
  } finally { db.close() }
}

async function derive(passphrase, salt) {
  const base = await crypto.subtle.importKey('raw', encode.encode(passphrase), 'PBKDF2', false, ['deriveKey'])
  return crypto.subtle.deriveKey({ name: 'PBKDF2', salt, iterations: 250000, hash: 'SHA-256' },
    base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])
}

function bytesToArray(bytes) { return Array.from(bytes) }

async function encrypt(value, passphrase) {
  const salt = crypto.getRandomValues(new Uint8Array(16))
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const key = await derive(passphrase, salt)
  const ciphertext = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, encode.encode(JSON.stringify(value)))
  return { salt: bytesToArray(salt), iv: bytesToArray(iv),
    ciphertext: bytesToArray(new Uint8Array(ciphertext)) }
}

async function decrypt(record, passphrase) {
  const key = await derive(passphrase, new Uint8Array(record.salt))
  const bytes = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: new Uint8Array(record.iv) },
    key, new Uint8Array(record.ciphertext))
  return JSON.parse(decode.decode(bytes))
}

export async function clearAccountQueue(user) {
  for (const row of await records()) {
    if (row.accountId === user.id || (!row.accountId && row.username === user.username.toLowerCase())) {
      await remove(row.id)
    }
  }
}

export default function OfflineJournal({ user, api }) {
  const [username, setUsername] = useState(user?.username || '')
  const [passphrase, setPassphrase] = useState('')
  const [energy, setEnergy] = useState('5')
  const [entryType, setEntryType] = useState('checkin')
  const [exercise, setExercise] = useState('')
  const [split, setSplit] = useState('upper')
  const [weight, setWeight] = useState('0')
  const [reps, setReps] = useState('10')
  const [sessionSets, setSessionSets] = useState([])
  const [meal, setMeal] = useState('')
  const [ingredients, setIngredients] = useState('')
  const [calories, setCalories] = useState('')
  const [labelChecked, setLabelChecked] = useState(false)
  const [message, setMessage] = useState('')
  const [allowStorage, setAllowStorage] = useState(false)
  useEffect(() => { records().catch(() => {}) }, [])
  const localDate = () => {
    const d = new Date()
    return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')
  }

  async function save(event) {
    event.preventDefault()
    setMessage('')
    if (!allowStorage) { setMessage('Choose the encrypted storage option first.'); return }
    if (!crypto?.subtle) { setMessage('Encrypted storage requires localhost or HTTPS.'); return }
    try {
      const safeName = user?.username || username.trim()
      if (!safeName || passphrase.length < 12) throw new Error('Enter your username and a passphrase of at least 12 characters.')
      if (entryType === 'food' && !labelChecked) throw new Error('Check the ingredient label before queuing food.')
      if (entryType === 'session' && !sessionSets.length) throw new Error('Add at least one set to the session.')
      const id = crypto.randomUUID()
      const data = entryType === 'checkin'
        ? { date: localDate(), energy_1_to_10: Number(energy), client_entry_id: id }
        : entryType === 'session'
          ? { date: localDate(), split_type: split, sets: sessionSets, client_entry_id: id }
          : entryType === 'workout'
          ? { date: localDate(), split_type: split, exercise_name: exercise, category: split,
              weight: Number(weight), reps: Number(reps), client_entry_id: id }
          : { date: localDate(), meal_name: meal, ingredients, calories: Number(calories),
              label_checked: true, client_entry_id: id }
      const payload = await encrypt({ kind: entryType, data }, passphrase)
      await add({ ...(user ? { accountId: user.id } : { username: safeName.toLowerCase() }),
        createdAt: Date.now(), ...payload })
      setAllowStorage(false)
      if (entryType === 'session') setSessionSets([])
      setMessage('Encrypted entry saved on this device. Sign in and sync when back online.')
    } catch (error) { setMessage(error.message) }
  }

  async function sync() {
    setMessage('')
    if (!api || !user) { setMessage('Sign in when the local server is available to sync.'); return }
    let count = 0
    let rejected = 0
    try {
      for (const record of await records()) {
        if (record.accountId ? record.accountId !== user.id : record.username !== user.username.toLowerCase()) continue
        const entry = await decrypt(record, passphrase)
        const path = entry.kind === 'session' ? '/api/workouts/offline-session'
          : entry.kind === 'workout' ? '/api/workouts/offline'
          : entry.kind === 'food' ? '/api/nutrition/food' : '/api/readiness'
        try {
          await api(path, { method: 'POST', body: JSON.stringify(entry.data || entry) })
        } catch (error) {
          if (error.status === 422 || error.status === 403) { rejected++; continue }
          throw error
        }
        await remove(record.id)
        count++
      }
      if (count) window.dispatchEvent(new Event('athlete-offline-synced'))
      setMessage(`Synced ${count} entry/entries. ${rejected} rejected by privacy settings or validation and kept encrypted.`)
    } catch { setMessage(`Synced ${count}; ${rejected} rejected entries remain. Unlock failed or connection lost; remaining entries were kept.`) }
  }

  async function discard() {
    setMessage('')
    const safeName = (user?.username || username.trim()).toLowerCase()
    if (!safeName || !passphrase) { setMessage('Enter the account name and offline passphrase first.'); return }
    try {
      const mine = (await records()).filter(record => record.accountId ? record.accountId === user?.id : record.username === safeName)
      for (const record of mine) await decrypt(record, passphrase)
      if (!window.confirm(`Delete ${mine.length} unsynced encrypted entries for ${safeName} from this device?`)) return
      for (const record of mine) await remove(record.id)
      setMessage(`Deleted ${mine.length} queued entries from this device.`)
    } catch { setMessage('The passphrase could not unlock all entries. Nothing was deleted.') }
  }

  return <section className="box mt-8 max-w-xl" aria-label="Offline entries">
    <h2 className="text-xl font-semibold">Encrypted offline entries</h2>
    <p className="mt-2 text-sm text-[#bcb4a5]">Opt in to save a check-in, workout set or session, or a labeled meal on this device. Keep your passphrase: it cannot be recovered, and clearing browser data deletes the queue. The queue has no account token. New entries expire after 30 days when this app opens. Nutrition and readiness choices on your account also govern sync.</p>
    <form onSubmit={save} className="mt-5 space-y-4">
      {!user && <label className="block text-sm">Account username<input className="field" value={username} onChange={e => setUsername(e.target.value)} required /></label>}
      <label className="block text-sm">Private offline passphrase<input className="field" type="password" minLength="12" value={passphrase} onChange={e => setPassphrase(e.target.value)} autoComplete="off" required /></label>
      <label className="block text-sm">Entry type<select className="field" value={entryType} onChange={e => setEntryType(e.target.value)}>
        <option value="checkin">Energy check-in</option><option value="workout">Workout set</option><option value="session">Workout session</option><option value="food">Meal</option>
      </select></label>
      {entryType === 'checkin' && <label className="block text-sm">Energy (1–10)<input className="field" type="number" min="1" max="10" value={energy} onChange={e => setEnergy(e.target.value)} required /></label>}
      {(entryType === 'workout' || entryType === 'session') && <>
        <label className="block text-sm">Workout category<select className="field" value={split} onChange={e => setSplit(e.target.value)}><option value="upper">Upper</option><option value="lower">Lower</option><option value="core">Core</option><option value="cardio">Cardio</option></select></label>
        <label className="block text-sm">Exercise name<input className="field" required value={exercise} onChange={e => setExercise(e.target.value)} /></label>
        <label className="block text-sm">Weight<input className="field" type="number" min="0" required value={weight} onChange={e => setWeight(e.target.value)} /></label>
        <label className="block text-sm">Reps<input className="field" type="number" min="0" required value={reps} onChange={e => setReps(e.target.value)} /></label>
        {entryType === 'session' && <>
          <button className="rounded-xl border border-[#e5a74c] px-4 py-3 text-sm" type="button" onClick={() => {
            if (exercise.trim().length < 2 || !Number.isFinite(Number(weight)) || Number(weight) < 0 || !Number.isInteger(Number(reps)) || Number(reps) < 0) {
              setMessage('Enter an exercise, nonnegative weight, and whole number of reps before adding a set.'); return
            }
            if (sessionSets.length >= 60) { setMessage('A session is limited to 60 sets.'); return }
            setSessionSets([...sessionSets, { exercise_name: exercise.trim(), category: split,
              weight: Number(weight), reps: Number(reps) }])
            setMessage('Set added to this session on this device.')
          }}>Add set to session</button>
          <p className="text-sm text-[#bcb4a5]">{sessionSets.length} set(s) ready to encrypt. Save to queue when finished.</p>
          {sessionSets.map((item, index) => <div className="flex items-center justify-between text-sm" key={index}>
            <span>{index + 1}. {item.exercise_name} · {item.weight} × {item.reps}</span>
            <button type="button" className="px-3 py-2 text-[#e5a74c]" onClick={() => setSessionSets(sessionSets.filter((_, i) => i !== index))}>Remove</button>
          </div>)}
        </>}
      </>}
      {entryType === 'food' && <>
        <label className="block text-sm">Meal name<input className="field" required value={meal} onChange={e => setMeal(e.target.value)} /></label>
        <label className="block text-sm">Full ingredients<input className="field" required value={ingredients} onChange={e => setIngredients(e.target.value)} /></label>
        <label className="block text-sm">Calories from label<input className="field" type="number" min="0" required value={calories} onChange={e => setCalories(e.target.value)} /></label>
        <label className="block text-sm"><input type="checkbox" className="mr-2" checked={labelChecked} onChange={e => setLabelChecked(e.target.checked)} />I checked the full ingredient label and cross-contact risks</label>
      </>}
      <label className="block text-sm"><input type="checkbox" className="mr-2" checked={allowStorage} onChange={e => setAllowStorage(e.target.checked)} />Store this entry encrypted on this device</label>
      <button className="btn">Save encrypted entry</button>
    </form>
    {user && <button className="mt-4 rounded-xl border border-[#e5a74c] px-4 py-3 text-sm" onClick={sync}>Unlock and sync queued entries</button>}
    <button className="ml-3 mt-4 rounded-xl border border-[#8f5248] px-4 py-3 text-sm" onClick={discard}>Discard unsynced entries</button>
    {message && <p className="mt-4 text-sm text-[#e5a74c]" role="status">{message}</p>}
  </section>
}
