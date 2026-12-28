import { useState } from 'react'
import { clearAccountQueue } from './OfflineJournal.jsx'

export const choices = {
  allergens: ['Allergen list', 'Use ingredients you list to screen text. Matches can be missed.'],
  nutrition: ['Nutrition and fueling logs', 'Save meals, targets and event plans to the training server.'],
  readiness: ['Readiness check-ins', 'Save your energy and recovery inputs, including imported check-ins.'],
  wearables: ['Wearable activity and Garmin preview', 'Save summaries from exported activities or optionally send a key and date to Garmin through your training server.'],
  squads: ['Squads', 'Join squads and post shared events. Workout sharing is a separate choice in each squad.'],
  squad_fueling: ['Squad fueling plans', 'Allow a fueling plan to be shared when you select a squad for that plan.'],
  coach: ['AI coach', 'Send questions to Ollama on your training server. Responses can be wrong.'],
  ai_memory: ['AI memory', 'Save coaching conversations and summaries from future logs. The coach can use them and store local embeddings. Turning this off clears conversation history, summaries and vector collections.'],
  photos: ['Food photo processing', 'Send the selected image to the training server and its Ollama vision service. The server saves the image and unverified estimate.'],
  voice: ['Voice processing', 'Send a short recording or answer text to speech services on the training server. You control when microphone access begins.'],
  visuals: ['Generated illustrations', 'Send illustration prompts to ComfyUI on the training server and cache its images there.'],
}

export default function PrivacyCenter({ api, privacy, reload, user, onDeleted }) {
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState('')
  const [password, setPassword] = useState('')
  const [confirmed, setConfirmed] = useState(false)

  async function run(action) {
    setPending(true)
    setMessage('')
    try { await action() }
    catch (error) { setMessage(error.message) }
    finally { setPending(false) }
  }

  async function change(purpose, enabled) {
    await run(async () => {
      try {
        const result = await api('/api/privacy/' + purpose, {
          method: 'PUT', body: JSON.stringify({ enabled, revision: privacy[purpose].revision }),
        })
        if (result.cleanup_pending) setMessage('Your choice is off. Vector storage is blocked while the server retries cleanup.')
      } finally { await reload() }
    })
  }

  async function download() {
    await run(async () => {
      const blob = await api('/api/export/archive.zip', { asBlob: true })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = 'athlete-archive.zip'
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    })
  }

  async function erase(event) {
    event.preventDefault()
    if (!confirmed) return
    await run(async () => {
      await api('/api/privacy/account', { method: 'DELETE', body: JSON.stringify({ password }) })
      try {
        await clearAccountQueue(user)
        onDeleted('Account deleted. Its queued entries on this device were removed.')
      } catch {
        onDeleted('Account deleted. Clear this site’s storage to remove any queued entries left on this device.')
      }
    })
  }

  return <section className="box max-w-3xl" aria-labelledby="privacy-title">
    <h2 id="privacy-title" className="text-2xl font-semibold">Privacy Center</h2>
    <p className="mt-3 text-sm">DRAFT FOR COUNSEL REVIEW</p>
    <p className="mt-3 text-sm text-[#bcb4a5]">Your choices apply to this account. Training and the exercise library remain available with these choices off. Camera and video need a separate action in Form Lab. Device storage has its own controls below the workspace.</p>
    {!privacy && <p role="status" className="mt-4">Privacy choices are unavailable. <button className="quiet-button" onClick={() => run(reload)}>Reload choices</button></p>}
    {privacy && <fieldset disabled={pending} className="mt-5 space-y-3">
      <legend>Optional processing</legend>
      {Object.entries(choices).map(([purpose, [label, explanation]]) => <label key={purpose} className="block rounded-xl border border-[#504a3e] p-3">
        <input type="checkbox" className="mr-2" checked={privacy[purpose]?.enabled === true}
          onChange={event => change(purpose, event.target.checked)} aria-describedby={`privacy-${purpose}`} />
        {label}
        <span id={`privacy-${purpose}`} className="mt-1 block text-sm text-[#bcb4a5]">{explanation}</span>
      </label>)}
    </fieldset>}
    <p className="mt-5 text-sm text-[#bcb4a5]">Advertising, marketing messages and app diagnostics uploads are unavailable.</p>
    <h3 className="mt-8 text-lg font-semibold">Export and delete</h3>
    <button type="button" className="btn mt-3" onClick={download} disabled={pending}>Download account archive</button>
    <p className="mt-3 text-sm text-[#bcb4a5]">The ZIP contains private data. Keep it somewhere secure. Other devices, backup copies and files you downloaded require separate cleanup. Existing subscriptions may need operator help.</p>
    <form className="mt-5 space-y-3" onSubmit={erase}>
      <label className="block text-sm">Current password to delete account
        <input className="field" autoComplete="current-password" type="password" required value={password} onChange={event => setPassword(event.target.value)} />
      </label>
      <label className="block text-sm"><input type="checkbox" className="mr-2" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />Permanently delete my account and its records</label>
      <button type="submit" className="quiet-button" disabled={pending || !confirmed}>Delete my account</button>
    </form>
    {message && <p role="alert" className="mt-4">{message}</p>}
  </section>
}
