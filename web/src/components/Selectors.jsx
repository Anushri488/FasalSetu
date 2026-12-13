import { useEffect, useMemo, useState } from 'react'
import { api } from '../lib/api'
import { useApp, useAsync } from '../lib/app'
import { cropLabel, stateLabel } from '../lib/strings'

const memo = {}
function cached(path, params) {
  const key = path + JSON.stringify(params || {})
  memo[key] ??= api(path, { params, auth: false }).catch((e) => {
    delete memo[key]
    throw e
  })
  return memo[key]
}

export function CropSelect({ value, onChange, id = 'crop', withPricesOnly = true }) {
  const { t, lang } = useApp()
  const { data } = useAsync(() => cached('/crops/', withPricesOnly ? { with_prices: 1 } : null), [withPricesOnly])
  const crops = data || []
  return (
    <div>
      <label className="label" htmlFor={id}>
        {t('crop')}
      </label>
      <select id={id} className="input" value={value || ''} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
        <option value="">{t('selectCrop')}</option>
        {crops.map((c) => (
          <option key={c.id} value={c.id}>
            {cropLabel(c, lang)}
          </option>
        ))}
      </select>
    </div>
  )
}

export function useCrop(id) {
  const { data } = useAsync(() => cached('/crops/'), [])
  return useMemo(() => (data || []).find((c) => c.id === id) || null, [data, id])
}

export function StateSelect({ value, onChange, allowAll = true, id = 'state' }) {
  const { t, lang } = useApp()
  const { data } = useAsync(() => cached('/states/'), [])
  return (
    <div>
      <label className="label" htmlFor={id}>
        {t('state')}
      </label>
      <select id={id} className="input" value={value || ''} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
        {allowAll && <option value="">{t('allStates')}</option>}
        {(data || []).map((s) => (
          <option key={s.id} value={s.id}>
            {stateLabel(s, lang)}
          </option>
        ))}
      </select>
    </div>
  )
}

export function DistrictSelect({ state, crop, value, onChange, id = 'district' }) {
  const { t } = useApp()
  const { data } = useAsync(
    () => (state ? cached('/districts/', crop ? { state, crop } : { state }) : Promise.resolve([])),
    [state, crop],
  )
  // A district picked for another crop may have no prices for this one.
  useEffect(() => {
    if (data && value && !data.some((d) => d.id === value)) onChange(null)
  }, [data, value, onChange])
  return (
    <div>
      <label className="label" htmlFor={id}>
        {t('district')}
      </label>
      <select
        id={id}
        className="input"
        value={value || ''}
        disabled={!state}
        onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
      >
        <option value="">{t('allDistricts')}</option>
        {(data || []).map((d) => (
          <option key={d.id} value={d.id}>
            {d.name}
          </option>
        ))}
      </select>
    </div>
  )
}

/** Searchable mandi picker; filters by state and (optionally) crop. */
export function MandiPicker({ state, crop, onPick, exclude = [], placeholder }) {
  const { t } = useApp()
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [list, setList] = useState([])

  useEffect(() => {
    let alive = true
    const h = setTimeout(() => {
      api('/mandis/', { params: { state, crop, search: q }, auth: false })
        .then((d) => alive && setList(d))
        .catch(() => alive && setList([]))
    }, 250)
    return () => {
      alive = false
      clearTimeout(h)
    }
  }, [q, state, crop])

  const shown = list.filter((m) => !exclude.includes(m.id)).slice(0, 30)
  return (
    <div className="relative">
      <input
        className="input"
        value={q}
        placeholder={placeholder || t('search')}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onChange={(e) => setQ(e.target.value)}
        aria-label={t('addMandi')}
      />
      {open && shown.length > 0 && (
        <ul className="absolute z-[1000] mt-1 max-h-72 w-full overflow-auto rounded-xl bg-white shadow-lg ring-1 ring-stone-200">
          {shown.map((m) => (
            <li key={m.id}>
              <button
                type="button"
                className="w-full px-3 py-2 text-left hover:bg-brand-50"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  onPick(m)
                  setQ('')
                  setOpen(false)
                }}
              >
                <span className="font-medium">{m.name}</span>{' '}
                <span className="text-sm text-stone-500">
                  {m.district}, {m.state}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
