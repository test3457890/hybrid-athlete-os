import React, { useState } from 'react'
import { createRoot } from 'react-dom/client'
import Workspace from './Workspace.jsx'
import OfflineJournal from './OfflineJournal.jsx'
import { Capacitor } from '@capacitor/core'
import { apiUrl } from './apiUrl.js'
import './style.css'

async function request(path, options = {}, token) {
  const { asBlob, ...fetchOptions } = options
  const response = await fetch(apiUrl(path, {
    native: Capacitor.isNativePlatform(), base: import.meta.env.VITE_API_BASE_URL || '',
  }), {
    ...fetchOptions,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...fetchOptions.headers,
    },
  })
  if (asBlob && response.ok) return response.blob()
  const body = await response.json()
  if (!response.ok) {
    const detail = body.detail
    const error = new Error(typeof detail === 'string' ? detail
      : Array.isArray(detail?.blocked_allergens) ? `Blocked allergens: ${detail.blocked_allergens.join(', ')}`
        : 'Request failed')
    error.status = response.status
    throw error
  }
  return body
}

const panels = [
  { icon: '▤', title: 'Training', description: 'Modes, workouts, and progress', phase: 'Available now' },
  { icon: '◉', title: 'Nutrition', description: 'Allergy checked meals and fueling', phase: 'Available now' },
  { icon: '◇', title: 'Form Lab', description: 'Live pose tracking and video review', phase: 'Live camera on Free' },
  { icon: '✧', title: 'Coach', description: 'Local Ollama chat with training history', phase: 'Local model required' },
  { icon: '⌁', title: 'Readiness', description: 'Private manual check-ins and export', phase: 'Available now' },
]

function App() {
  const [token, setToken] = useState('')
  const [user, setUser] = useState(null)
  const [tab, setTab] = useState('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [inviteCode, setInviteCode] = useState('')
  const [allergens, setAllergens] = useState('')
  const [issuedInvite, setIssuedInvite] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      const result = await request(tab === 'login' ? '/api/auth/login' : '/api/auth/register', {
        method: 'POST',
        body: JSON.stringify(tab === 'login'
          ? { username, password }
          : { username, password, invite_code: inviteCode,
              blocked_allergens: allergens.split(',').map(x => x.trim()).filter(Boolean) }),
      })
      setToken(result.access_token)
      setUser(result.user)
      setPassword('')
    } catch (cause) {
      setError(cause.message)
    } finally {
      setBusy(false)
    }
  }

  async function generateInvite() {
    setError('')
    try {
      const result = await request('/api/auth/invites', { method: 'POST' }, token)
      setIssuedInvite(result.invite_code)
    } catch (cause) { setError(cause.message) }
  }

  return <div className="app-shell min-h-screen bg-[#171715] text-[#f0e9da]">
    <header className="app-header border-b border-[#35332c] px-6 py-5 md:px-12">
      <div className="mx-auto flex max-w-6xl items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#e5a74c] text-xl font-bold text-[#171715]">H</span>
          <span className="font-semibold tracking-wide">HYBRID <span className="text-[#e5a74c]">ATHLETE</span> OS</span>
        </div>
        {user && <button className="text-sm text-[#bbb2a0] hover:text-white" onClick={() => {
          setToken(''); setUser(null); setIssuedInvite('')
        }}>Sign out</button>}
      </div>
    </header>
    <main className="mx-auto max-w-6xl px-6 pb-24 pt-16 md:px-12">
      {!user ? <>
      <div className="landing-grid grid gap-12 md:grid-cols-[1.15fr_0.85fr] md:items-center">
        <div>
          <div className="eyebrow mb-6 inline-flex rounded-full border border-[#6b5535] bg-[#30291f] px-4 py-2 text-xs font-semibold tracking-[.18em] text-[#efbd71]">BUILT FOR THE WHOLE ATHLETE</div>
          <h1 className="max-w-xl text-5xl font-semibold leading-[1.08] tracking-tight md:text-7xl">Train with<br/><span className="text-[#e5a74c]">intention.</span></h1>
          <p className="mt-8 max-w-lg text-lg leading-8 text-[#bcb4a5]">One place for stronger sessions, smarter fueling, and movement you can see. Train with an on-device form lab and a private local coach.</p>
          {Capacitor.isNativePlatform() && !import.meta.env.VITE_API_BASE_URL &&
            <p role="alert" className="mt-4 rounded-xl bg-[#49302b] p-4 text-[#ffd3bd]">This mobile build needs an HTTPS training server address before you can sign in.</p>}
          <div className="mt-10 flex flex-wrap gap-3 text-sm text-[#d5cbb9]">
            <span className="rounded-lg border border-[#3c392f] px-4 py-2">Local SQLite data</span>
            <span className="rounded-lg border border-[#3c392f] px-4 py-2">Private accounts</span>
            <span className="rounded-lg border border-[#3c392f] px-4 py-2">Free plan available</span>
          </div>
        </div>
        <section className="rounded-3xl border border-[#3b372d] bg-[#24231f] p-7 shadow-2xl md:p-9" aria-label="Account">
          <div className="mb-7 flex gap-6 border-b border-[#3b372d] text-sm">
            {['login', 'register'].map(item => <button key={item} type="button" onClick={() => { setTab(item); setError('') }}
              className={`pb-4 capitalize ${tab === item ? 'border-b-2 border-[#e5a74c] font-semibold text-[#e5a74c]' : 'text-[#afa697]'}`}>{item === 'login' ? 'Sign in' : 'Join with invite'}</button>)}
          </div>
          <h2 className="mb-2 text-2xl font-semibold">{tab === 'login' ? 'Welcome back' : 'Create your account'}</h2>
          <p className="mb-7 text-sm text-[#b2a99a]">{tab === 'login' ? 'Your data stays on your local server.' : 'Ask your admin for a one-time invite code.'}</p>
          <form className="space-y-5" onSubmit={submit}>
            <label className="block text-sm text-[#d8cfbd]">Username<input required minLength="3" maxLength="50" autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} className="field" /></label>
            <label className="block text-sm text-[#d8cfbd]">Password<input required minLength="12" type="password" autoComplete={tab === 'login' ? 'current-password' : 'new-password'} value={password} onChange={e => setPassword(e.target.value)} className="field" /></label>
            {tab === 'register' && <>
              <label className="block text-sm text-[#d8cfbd]">Invite code<input required value={inviteCode} onChange={e => setInviteCode(e.target.value)} className="field" /></label>
              <label className="block text-sm text-[#d8cfbd]">Allergens <span className="text-[#a79c8a]">(comma separated)</span><input value={allergens} onChange={e => setAllergens(e.target.value)} placeholder="e.g. sesame, dairy" className="field" /></label>
            </>}
            {error && <p role="alert" className="rounded-xl bg-[#49302b] p-3 text-sm text-[#ffd3bd]">{error}</p>}
            <button disabled={busy} className="w-full rounded-xl bg-[#e5a74c] px-5 py-4 font-semibold text-[#201a11] transition hover:bg-[#f3ba67] disabled:opacity-50">{busy ? 'Working…' : tab === 'login' ? 'Sign in' : 'Create account'}</button>
          </form>
        </section>
      </div>
      <OfflineJournal />
      </> : <>
        <div className="dashboard-hero mb-12">
          <p className="mb-3 text-sm font-semibold uppercase tracking-[.2em] text-[#e5a74c]">Your workspace</p>
          <h1 className="text-4xl font-semibold md:text-5xl">Welcome, {user.username}.</h1>
          <p className="mt-4 max-w-xl text-[#bcb4a5]">Build your next session. Review your movement. Stay ready for whatever you train for.</p>
        </div>
        <div className="module-grid grid gap-4 md:grid-cols-2">
          {panels.map(panel => <section key={panel.title} className="module-card rounded-2xl border border-[#3b372d] bg-[#24231f] p-7">
            <div className="mb-9 text-3xl text-[#e5a74c]">{panel.icon}</div>
            <h2 className="text-2xl font-semibold">{panel.title}</h2>
            <p className="mt-2 text-[#bcb4a5]">{panel.description}</p>
            <p className="mt-6 text-xs font-semibold uppercase tracking-widest text-[#e5a74c]">{panel.phase}</p>
          </section>)}
        </div>
        <Workspace api={(path, options) => request(path, options, token)} user={user} />
        <OfflineJournal user={user} api={(path, options) => request(path, options, token)} />
        {user.role === 'admin' && <section className="mt-8 rounded-2xl border border-[#64523a] bg-[#29261f] p-7">
          <h2 className="text-xl font-semibold">Invite a training partner</h2>
          <p className="mt-2 text-sm text-[#bcb4a5]">Generate a single-use code and share it privately.</p>
          <button onClick={generateInvite} className="mt-5 rounded-xl bg-[#e5a74c] px-5 py-3 font-semibold text-[#201a11]">Generate invite</button>
          {issuedInvite && <p className="mt-5 break-all rounded-xl bg-[#171715] p-4 font-mono text-sm" aria-live="polite">{issuedInvite}</p>}
          {error && <p role="alert" className="mt-4 text-[#ffd3bd]">{error}</p>}
        </section>}
      </>}
    </main>
  </div>
}

createRoot(document.getElementById('root')).render(<App />)
