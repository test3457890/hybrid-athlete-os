const fileLimit = 5 * 1024 * 1024

function kindOf(sport) {
  const type = String(sport ?? '').toLowerCase()
  if (/hik/.test(type)) return 'Hike'
  if (/walk/.test(type)) return 'Walk'
  if (/run/.test(type)) return 'Run'
  if (/cycl|bik|rid/.test(type)) return 'Ride'
  if (/swim/.test(type)) return 'Swim'
  return 'Workout'
}

function amount(value, maximum) {
  return Number.isFinite(value) && value >= 0 && value <= maximum ? Math.round(value) : null
}

function children(node, name) {
  return Array.from(node?.children ?? []).filter(child => child.localName === name)
}

function child(node, name) {
  return children(node, name)[0]
}

function value(node, name) {
  return child(node, name)?.textContent.trim() || null
}

function total(laps, name) {
  const values = laps.map(lap => value(lap, name)).filter(item => item !== null)
  return values.length ? values.reduce((sum, item) => sum + Number(item), 0) : null
}

function parseXml(bytes, extension) {
  const text = new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  if (/<!\s*(?:DOCTYPE|ENTITY)\b/i.test(text)) throw new Error('Activity XML declarations are unsupported.')
  const xml = new DOMParser().parseFromString(text, 'application/xml')
  if (extension === 'TCX' && xml.documentElement.localName === 'TrainingCenterDatabase') {
    const activities = children(child(xml.documentElement, 'Activities'), 'Activity')
    if (activities.length !== 1) throw new Error('Choose a TCX file with one activity.')
    const activity = activities[0]
    const laps = children(activity, 'Lap')
    return {
      start: value(activity, 'Id') ?? laps[0]?.getAttribute('StartTime'),
      kind: kindOf(activity.getAttribute('Sport')),
      duration: total(laps, 'TotalTimeSeconds'),
      distance: total(laps, 'DistanceMeters'),
    }
  }
  if (extension === 'GPX' && xml.documentElement.localName === 'gpx') {
    const tracks = children(xml.documentElement, 'trk')
    if (tracks.length !== 1) throw new Error('Choose a GPX file with one track.')
    const points = children(tracks[0], 'trkseg').flatMap(segment => children(segment, 'trkpt'))
    const times = points.map(point => value(point, 'time')).filter(Boolean)
    return {
      start: times[0],
      kind: kindOf(value(tracks[0], 'type')),
      duration: times.length > 1 ? (Date.parse(times.at(-1)) - Date.parse(times[0])) / 1000 : null,
      distance: null,
    }
  }
  throw new Error('Choose a valid FIT, TCX, or GPX activity file.')
}

async function parseFit(bytes) {
  const { Decoder, Stream } = await import('@garmin/fitsdk')
  const decoder = new Decoder(Stream.fromArrayBuffer(bytes))
  if (!decoder.checkIntegrity()) throw new Error('The FIT activity failed its integrity check.')
  const { messages, errors } = decoder.read({ mergeHeartRates: false })
  const sessions = messages.sessionMesgs ?? []
  if (errors.length || !sessions.length) throw new Error('The FIT file has no readable activity session.')
  const first = sessions[0]
  function sum(field) {
    const values = sessions.map(session => session[field]).filter(Number.isFinite)
    return values.length ? values.reduce((total, value) => total + value, 0) : null
  }
  return {
    start: first.startTime,
    kind: sessions.length === 1 ? kindOf(first.sport) : 'Workout',
    duration: sum('totalTimerTime'),
    distance: sum('totalDistance'),
  }
}

export async function previewActivity(file) {
  if (!file.size || file.size > fileLimit) throw new Error('Choose an activity file under 5 MB.')
  const extension = file.name.split('.').at(-1).toUpperCase()
  if (!['FIT', 'TCX', 'GPX'].includes(extension)) throw new Error('Choose a FIT, TCX, or GPX file.')
  const bytes = await file.arrayBuffer()
  const result = extension === 'FIT' ? await parseFit(bytes) : parseXml(bytes, extension)
  const start = new Date(result.start ?? NaN)
  if (!Number.isFinite(start.valueOf())) throw new Error('The activity needs a valid start time.')
  const fingerprint = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)),
    byte => byte.toString(16).padStart(2, '0')).join('')
  return {
    date: start.toISOString().slice(0, 10),
    file_type: extension,
    kind: result.kind,
    duration_seconds: amount(result.duration, 604800),
    distance_meters: amount(result.distance, 10_000_000),
    fingerprint,
  }
}
