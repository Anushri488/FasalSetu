import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useApp } from '../lib/app'

/** Lets the farmer set their location by GPS or by typing a village name. */
export default function PlacePicker({ compact = false }) {
  const { t, place, setPlace } = useApp()
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [editing, setEditing] = useState(!place)

  useEffect(() => setEditing(!place), [place])

  useEffect(() => {
    if (q.trim().length < 3) {
      setResults([])
      return
    }
    let alive = true
    const h = setTimeout(() => {
      api('/geocode/', { params: { q }, auth: false })
        .then((d) => alive && setResults(d.results))
        .catch((e) => alive && setErr(e.message))
    }, 600)
    return () => {
      alive = false
      clearTimeout(h)
    }
  }, [q])

  const gps = () => {
    if (!navigator.geolocation) return setErr('GPS not available')
    setBusy(true)
    setErr('')
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setPlace({ lat: pos.coords.latitude, lon: pos.coords.longitude, name: `GPS ${pos.coords.latitude.toFixed(3)}, ${pos.coords.longitude.toFixed(3)}` })
        setBusy(false)
      },
      (e) => {
        setErr(e.message)
        setBusy(false)
      },
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 600000 },
    )
  }

  if (place && !editing) {
    return (
      <div className={`flex flex-wrap items-center gap-2 ${compact ? '' : 'rounded-xl bg-brand-50 p-3 ring-1 ring-brand-200'}`}>
        <span aria-hidden>📍</span>
        <span className="font-medium">{place.name}</span>
        <button className="text-sm font-semibold text-brand-700 underline" onClick={() => setEditing(true)}>
          {t('override')}
        </button>
      </div>
    )
  }

  return (
    <div className="space-y-2">
      <label className="label" htmlFor="place">
        {t('yourLocation')}
      </label>
      <div className="flex flex-col gap-2 sm:flex-row">
        <div className="relative flex-1">
          <input id="place" className="input" placeholder={t('searchPlace')} value={q} onChange={(e) => setQ(e.target.value)} />
          {results.length > 0 && (
            <ul className="absolute z-[1000] mt-1 max-h-72 w-full overflow-auto rounded-xl bg-white shadow-lg ring-1 ring-stone-200">
              {results.map((r, i) => (
                <li key={i}>
                  <button
                    className="w-full px-3 py-2 text-left text-sm hover:bg-brand-50"
                    onClick={() => {
                      setPlace({ lat: r.lat, lon: r.lon, name: r.name.split(',').slice(0, 3).join(',') })
                      setQ('')
                      setResults([])
                    }}
                  >
                    {r.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <button className="btn-ghost" onClick={gps} disabled={busy}>
          📍 {busy ? t('locating') : t('useGps')}
        </button>
      </div>
      {err && <p className="text-sm text-red-700">{err}</p>}
    </div>
  )
}
