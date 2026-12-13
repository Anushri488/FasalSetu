import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import PlacePicker from '../components/PlacePicker'
import { CropSelect, MandiPicker, StateSelect } from '../components/Selectors'
import { ErrorBox, PageHeader, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useApp, useAsync, usePersistent } from '../lib/app'
import { fmtDate, fmtDuration, rupees } from '../lib/format'

function NumberField({ id, label, value, onChange, step = 'any', min = 0 }) {
  return (
    <div>
      <label className="label" htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        type="number"
        inputMode="decimal"
        className="input"
        min={min}
        step={step}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  )
}

export default function Profit() {
  const { t, lang, place, user } = useApp()
  const [params] = useSearchParams()
  const [crop, setCrop] = usePersistent('crop', null)
  const [state, setState] = usePersistent('state', null)
  const [qty, setQty] = usePersistent('qty', 50)
  const [vehicle, setVehicle] = usePersistent('vehicle', '')
  const [costs, setCosts] = usePersistent('costs', { loading_per_qtl: 5, unloading_per_qtl: 5, commission_pct: 0, market_fee_pct: 0, other_costs: 0 })
  const [mandis, setMandis] = useState([])
  const [overrides, setOverrides] = useState({})
  const [editing, setEditing] = useState(null)
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [savedMsg, setSavedMsg] = useState('')

  const { data: vehicles } = useAsync(() => api('/vehicles/', { auth: false }), [])

  // Pre-fill from links like /profit?crop=3&mandi=12
  useEffect(() => {
    const c = Number(params.get('crop'))
    const m = Number(params.get('mandi'))
    if (c) setCrop(c)
    if (m) api(`/mandis/${m}/`, { auth: false }).then((d) => setMandis((prev) => (prev.some((x) => x.id === m) ? prev : [...prev, d.mandi])))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!vehicle && vehicles?.length) setVehicle(vehicles.find((v) => v.name.startsWith('Tractor'))?.id || vehicles[0].id)
  }, [vehicles, vehicle, setVehicle])

  const calculate = async () => {
    setBusy(true)
    setError(null)
    setSavedMsg('')
    const body = {
      crop,
      quantity: Number(qty),
      mandi_ids: mandis.map((m) => m.id),
      origin: place ? { lat: place.lat, lon: place.lon } : null,
      vehicle_type: vehicle || null,
      ...Object.fromEntries(Object.entries(costs).map(([k, v]) => [k, Number(v) || 0])),
      overrides: Object.fromEntries(
        Object.entries(overrides).map(([id, o]) => [id, Object.fromEntries(Object.entries(o).filter(([, v]) => v !== '' && v !== null))]),
      ),
    }
    try {
      setResult({ ...(await api('/profit/calculate/', { method: 'POST', body, auth: false })), _body: body })
    } catch (e) {
      setError(e)
      setResult(null)
    } finally {
      setBusy(false)
    }
  }

  const save = async () => {
    const title = `${result.crop} · ${result.quantity_quintals} qtl · ${new Date().toLocaleDateString('en-IN')}`
    const { _body, ...res } = result
    await api('/comparisons/', { method: 'POST', body: { title, payload: _body, result: res } })
    setSavedMsg(t('saved'))
  }

  const setOverride = (id, k, v) => setOverrides((o) => ({ ...o, [id]: { ...o[id], [k]: v } }))
  const rec = result?.recommendation

  return (
    <>
      <PageHeader title={t('nav_profit')} subtitle={t('tagline')} />

      <div className="grid gap-4 lg:grid-cols-[2fr_3fr]">
        <div className="card space-y-4">
          <CropSelect value={crop} onChange={setCrop} />
          <NumberField id="qty" label={t('quantity')} value={qty} onChange={setQty} min={0.1} />
          <div>
            <label className="label" htmlFor="vehicle">
              {t('vehicle')}
            </label>
            <select id="vehicle" className="input" value={vehicle || ''} onChange={(e) => setVehicle(Number(e.target.value))}>
              {(vehicles || []).map((v) => (
                <option key={v.id} value={v.id}>
                  {lang === 'hi' && v.name_hi ? v.name_hi : v.name} – {Number(v.capacity_quintals)} qtl, ₹{Number(v.rate_per_km)}/km
                </option>
              ))}
            </select>
          </div>
          <PlacePicker compact />

          <div>
            <span className="label">{t('chooseMandis')}</span>
            <div className="mb-2 flex flex-wrap gap-2">
              {mandis.map((m) => (
                <span key={m.id} className="chip gap-1 bg-brand-100 py-1 text-sm text-brand-900">
                  {m.name}
                  <button aria-label="remove" onClick={() => setMandis(mandis.filter((x) => x.id !== m.id))}>
                    ✕
                  </button>
                </span>
              ))}
              {mandis.length === 0 && place && <span className="text-sm text-stone-500">{t('autoNearby')}</span>}
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              <StateSelect value={state} onChange={setState} id="pstate" />
              <div>
                <span className="label">{t('addMandi')}</span>
                <MandiPicker
                  state={state}
                  crop={crop}
                  exclude={mandis.map((m) => m.id)}
                  onPick={(m) => mandis.length < 10 && setMandis([...mandis, m])}
                />
              </div>
            </div>
          </div>

          <button className="text-sm font-semibold text-brand-700" onClick={() => setShowAdvanced(!showAdvanced)}>
            {showAdvanced ? '▾' : '▸'} {t('advanced')}
          </button>
          {showAdvanced && (
            <div className="grid grid-cols-2 gap-3">
              {[
                ['loading_per_qtl', 'loading_cost'],
                ['unloading_per_qtl', 'unloading_cost'],
                ['commission_pct', 'commission'],
                ['market_fee_pct', 'marketFee'],
                ['other_costs', 'otherCosts'],
              ].map(([k, label]) => (
                <NumberField key={k} id={k} label={t(label)} value={costs[k]} onChange={(v) => setCosts({ ...costs, [k]: v })} />
              ))}
            </div>
          )}

          <button className="btn-primary w-full py-3 text-lg" disabled={!crop || !qty || busy || (!mandis.length && !place)} onClick={calculate}>
            {busy ? t('loading') : t('calculate')}
          </button>
          <ErrorBox error={error} />
        </div>

        <div className="space-y-3">
          {busy && <Spinner />}
          {rec && (
            <div className="card bg-brand-800 text-white ring-0">
              <div className="text-sm opacity-80">{t('bestOption')}</div>
              <div className="mt-1 text-3xl font-bold">{rec.mandi}</div>
              <div className="mt-1 text-lg">
                {t('netRealization')}: <b>{rupees(rec.net_realization)}</b>
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-sm">
                {rec.gain_vs_next > 0 && (
                  <span className="rounded-lg bg-white/15 px-2 py-1">
                    +{rupees(rec.gain_vs_next)} {t('moreThanNext')} ({rec.next_mandi})
                  </span>
                )}
                {rec.gain_vs_nearest > 0 && (
                  <span className="rounded-lg bg-white/15 px-2 py-1">
                    +{rupees(rec.gain_vs_nearest)} {t('moreThanNearest')} ({rec.nearest_mandi})
                  </span>
                )}
              </div>
              {!rec.highest_price_is_best && <p className="mt-3 rounded-lg bg-harvest/90 p-2 text-sm text-stone-900">💡 {t('highestNotBest')}</p>}
            </div>
          )}

          {result?.options.map((o, i) => (
            <div key={o.mandi_id} className={`card ${i === 0 ? 'ring-2 ring-brand-500' : ''}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="text-lg font-bold">
                    {i + 1}. {o.mandi}
                  </div>
                  <div className="text-sm text-stone-500">
                    {o.district}
                    {o.distance_km !== null && (
                      <>
                        {' '}
                        · {o.distance_km} {t('km')}
                        {o.duration_min ? ` · ${fmtDuration(o.duration_min, t)}` : ''}
                      </>
                    )}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-xs text-stone-500">{t('netRealization')}</div>
                  <div className="text-2xl font-bold text-brand-800 tabular-nums">{rupees(o.net_realization)}</div>
                  <div className="text-xs text-stone-500">
                    {rupees(o.net_per_quintal)} / qtl
                  </div>
                </div>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-3">
                <div>
                  <dt className="text-stone-500">{t('modalPrice')}</dt>
                  <dd className="font-semibold tabular-nums">
                    {rupees(o.modal_price)} {o.price_date && <span className="text-xs font-normal text-stone-500">({fmtDate(o.price_date, lang)})</span>}
                  </dd>
                </div>
                <div>
                  <dt className="text-stone-500">{t('revenue')}</dt>
                  <dd className="font-semibold tabular-nums">{rupees(o.revenue)}</dd>
                </div>
                <div>
                  <dt className="text-stone-500">
                    {t('transport')} {o.transport.trips ? `(${o.transport.trips} ${t('trips')})` : ''}
                  </dt>
                  <dd className="font-semibold text-red-700 tabular-nums">−{rupees(o.costs.transport)}</dd>
                </div>
                <div>
                  <dt className="text-stone-500">{t('loading_cost').split(' (')[0]} + {t('unloading_cost').split(' (')[0]}</dt>
                  <dd className="font-semibold text-red-700 tabular-nums">−{rupees(o.costs.loading + o.costs.unloading)}</dd>
                </div>
                {o.costs.commission + o.costs.market_fee + o.costs.other > 0 && (
                  <div>
                    <dt className="text-stone-500">{t('commission').split(' (')[0]} / {t('otherCosts').split(' (')[0]}</dt>
                    <dd className="font-semibold text-red-700 tabular-nums">−{rupees(o.costs.commission + o.costs.market_fee + o.costs.other)}</dd>
                  </div>
                )}
                <div>
                  <dt className="text-stone-500">{t('totalCosts')}</dt>
                  <dd className="font-semibold text-red-700 tabular-nums">−{rupees(o.costs.total)}</dd>
                </div>
              </dl>
              {o.warnings.length > 0 && <p className="mt-2 text-xs text-amber-700">⚠️ {o.warnings.join(' ')}</p>}
              <button className="mt-2 text-sm font-semibold text-brand-700" onClick={() => setEditing(editing === o.mandi_id ? null : o.mandi_id)}>
                ✏️ {t('override')}
              </button>
              {editing === o.mandi_id && (
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <NumberField id={`p${o.mandi_id}`} label={t('priceOverride')} value={overrides[o.mandi_id]?.modal_price ?? ''} onChange={(v) => setOverride(o.mandi_id, 'modal_price', v)} />
                  <NumberField id={`tc${o.mandi_id}`} label={t('transportOverride')} value={overrides[o.mandi_id]?.transport_cost ?? ''} onChange={(v) => setOverride(o.mandi_id, 'transport_cost', v)} />
                  <button className="btn-ghost col-span-2 py-1.5 text-sm" onClick={calculate}>
                    {t('calculate')}
                  </button>
                </div>
              )}
            </div>
          ))}

          {result?.unavailable.map((u) => (
            <div key={u.mandi_id} className="rounded-xl bg-stone-100 p-3 text-sm text-stone-600">
              <b>{u.mandi}</b>: {u.error}
            </div>
          ))}

          {result && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-stone-500">{result.disclaimer}</p>
              {user && (
                <button className="btn-ghost py-1.5 text-sm" onClick={save} disabled={!!savedMsg}>
                  💾 {savedMsg || t('saveComparison')}
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </>
  )
}
