import { useEffect, useRef, useState } from 'react'
import { previewActivity } from './activityImport.js'

export default function ActivityImport({ api, onSaved }) {
  const [activity, setActivity] = useState(null)
  const [message, setMessage] = useState('')
  const [saving, setSaving] = useState(false)
  const selection = useRef(0)
  useEffect(() => () => { selection.current++ }, [])

  async function select(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    const attempt = ++selection.current
    setActivity(null)
    setMessage('Reading activity on this device…')
    try {
      const next = await previewActivity(file)
      if (attempt !== selection.current) return
      setActivity(next)
      setMessage('')
    } catch (error) {
      if (attempt === selection.current) setMessage(error.message)
    }
  }

  async function save() {
    setSaving(true)
    try {
      const result = await api('/api/wearables/activity', { method: 'POST', body: JSON.stringify(activity) })
      setActivity(null)
      setMessage(result.duplicate ? 'This activity is already in your history.' : 'Saved to your private workout history.')
      await onSaved()
    } catch (error) {
      setMessage(error.message)
    } finally {
      setSaving(false)
    }
  }

  return <div className="mt-8">
    <h3 className="font-semibold">Import a watch activity</h3>
    <p className="mt-2 text-sm text-[#bcb4a5]">Choose an exported FIT, TCX, or GPX file. Saving sends the activity date, type, available totals and a duplicate check ID to your training server. The original file, GPS route, and heart-rate samples stay on this device.</p>
    <label className="mt-3 block text-sm">Activity file
      <input className="mt-2 block max-w-full" type="file" accept=".fit,.tcx,.gpx" onChange={select} disabled={saving} />
    </label>
    {activity && <div className="mt-4 rounded-xl bg-[#171715] p-4">
      <p>{activity.kind} · {activity.date} UTC</p>
      {activity.duration_seconds !== null && <p>{Math.floor(activity.duration_seconds / 60)} min {activity.duration_seconds % 60} sec</p>}
      {activity.distance_meters !== null && <p>{(activity.distance_meters / 1000).toFixed(2)} km</p>}
      <button className="btn mt-3" disabled={saving} onClick={save}>Save private activity</button>
    </div>}
    {message && <p role="status" className="mt-3 text-sm">{message}</p>}
  </div>
}
