import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useState } from 'react'
import { CircleMarker, GeoJSON, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet'
import { Link } from 'react-router-dom'
import FavoriteButton from '../components/FavoriteButton'
import PlacePicker from '../components/PlacePicker'
import { CropSelect } from '../components/Selectors'
import { AgeBadge, Empty, ErrorBox, PageHeader, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useApp, useAsync, usePersistent } from '../lib/app'
import { fmtDuration, rupees } from '../lib/format'

function FitBounds({ points }) {
  const map = useMap()
  useEffect(() => {
    if (points.length) map.fitBounds(L.latLngBounds(points), { padding: [30, 30], maxZoom: 11 })
  }, [map, points])
  return null
}

export default function Nearby() {
  const { t, place } = useApp()
  const [crop, setCrop] = usePersistent('crop', null)
  const [radius, setRadius] = usePersistent('radius', 50)
  const [selected, setSelected] = useState(null)
  const [routeData, setRouteData] = useState(null)

  const { data, error, loading, reload } = useAsync(
    () =>
      place
        ? api('/mandis/nearby/', { params: { lat: place.lat, lon: place.lon, radius, crop, limit: 25 }, auth: false })
        : Promise.resolve(null),
    [place?.lat, place?.lon, radius, crop],
  )

  useEffect(() => {
    setRouteData(null)
    if (!selected || !place) return
    let alive = true
    api('/route/', { params: { lat: place.lat, lon: place.lon, mandi: selected }, auth: false })
      .then((r) => alive && setRouteData(r))
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [selected, place])

  const results = data?.results || []
  const points = place ? [[place.lat, place.lon], ...results.map((r) => [r.latitude, r.longitude])] : []

  return (
    <>
      <PageHeader title={t('nav_nearby')} />
      <div className="card mb-4 grid gap-3 md:grid-cols-[2fr_1fr_1fr]">
        <PlacePicker />
        <CropSelect value={crop} onChange={setCrop} />
        <div>
          <label className="label" htmlFor="radius">
            {t('radius')}: {radius} {t('km')}
          </label>
          <input
            id="radius"
            type="range"
            min="10"
            max="200"
            step="10"
            value={radius}
            onChange={(e) => setRadius(Number(e.target.value))}
            className="w-full accent-brand-700"
          />
        </div>
      </div>

      {!place && <Empty icon="📍">{t('setLocationFirst')}</Empty>}
      <ErrorBox error={error} onRetry={reload} />

      {place && (
        <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
          <div className="card overflow-hidden p-0 sm:p-0">
            <MapContainer center={[place.lat, place.lon]} zoom={9} style={{ height: 480 }} scrollWheelZoom={false}>
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              <FitBounds points={points} />
              <CircleMarker center={[place.lat, place.lon]} radius={9} pathOptions={{ color: '#1d4ed8', fillColor: '#3b82f6', fillOpacity: 0.9 }}>
                <Popup>{place.name}</Popup>
              </CircleMarker>
              {results.map((m) => (
                <CircleMarker
                  key={m.id}
                  center={[m.latitude, m.longitude]}
                  radius={selected === m.id ? 11 : 8}
                  eventHandlers={{ click: () => setSelected(m.id) }}
                  pathOptions={{
                    color: '#14532d',
                    fillColor: m.geo_precision === 'district' ? '#fbbf24' : '#22c55e',
                    fillOpacity: 0.9,
                  }}
                >
                  <Popup>
                    <b>{m.name}</b>
                    <br />
                    {m.distance_km} {t('km')} · {fmtDuration(m.duration_min, t)}
                    {m.price && (
                      <>
                        <br />
                        {rupees(m.price.modal_price)} {t('perQuintal')}
                      </>
                    )}
                  </Popup>
                </CircleMarker>
              ))}
              {routeData?.geometry && <GeoJSON key={selected} data={routeData.geometry} style={{ color: '#1d4ed8', weight: 5, opacity: 0.7 }} />}
            </MapContainer>
          </div>

          <div className="card max-h-[480px] overflow-y-auto">
            {loading && <Spinner />}
            {!loading && results.length === 0 && <Empty icon="🗺️">{t('noNearby')}</Empty>}
            <ul className="space-y-2">
              {results.map((m) => (
                <li
                  key={m.id}
                  className={`rounded-xl p-3 ring-1 transition ${selected === m.id ? 'bg-brand-50 ring-brand-400' : 'ring-stone-200 hover:bg-stone-50'}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <button className="text-left" onClick={() => setSelected(m.id)}>
                      <div className="font-semibold">{m.name}</div>
                      <div className="text-sm text-stone-500">
                        {m.district}, {m.state}
                        {m.geo_precision === 'district' && <span className="ml-1 chip bg-amber-100 text-amber-800">{t('approxLocation')}</span>}
                      </div>
                    </button>
                    <FavoriteButton mandiId={m.id} />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                    <span>
                      🛣️ <b>{m.distance_km}</b> {t('km')}
                      {m.source === 'estimate' && <span className="text-stone-500"> ({t('roadEstimate')})</span>}
                    </span>
                    <span>⏱️ {fmtDuration(m.duration_min, t)}</span>
                    {m.price && (
                      <span className="font-semibold text-brand-800">
                        {rupees(m.price.modal_price)}/{t('perQuintal').split('/')[1]} <AgeBadge days={m.price.days_old} />
                      </span>
                    )}
                  </div>
                  {selected === m.id && (
                    <div className="mt-3 space-y-2">
                      <div className="flex flex-wrap gap-2">
                        {routeData && (
                          <a className="btn-ghost py-1.5 text-sm" href={routeData.google_maps_url} target="_blank" rel="noreferrer">
                            🧭 {t('directions')}
                          </a>
                        )}
                        {crop && (
                          <Link className="btn-ghost py-1.5 text-sm" to={`/profit?crop=${crop}&mandi=${m.id}`}>
                            🧮 {t('nav_profit')}
                          </Link>
                        )}
                      </div>
                      {routeData?.steps?.length > 0 && (
                        <ol className="max-h-40 list-decimal overflow-y-auto pl-5 text-sm text-stone-600">
                          {routeData.steps.map((s, i) => (
                            <li key={i}>
                              {s.instruction} {s.distance_km > 0 && <span className="text-stone-400">({s.distance_km} km)</span>}
                            </li>
                          ))}
                        </ol>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
            {data?.mandis_without_location > 0 && (
              <p className="mt-3 text-xs text-stone-500">
                {data.mandis_without_location} mandis not yet on the map (location being added).
              </p>
            )}
          </div>
        </div>
      )}
    </>
  )
}
