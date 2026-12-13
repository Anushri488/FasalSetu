import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import { CropSelect, MandiPicker } from '../components/Selectors'
import { ErrorBox, PageHeader, Spinner } from '../components/ui'
import { api } from '../lib/api'
import { useApp, useAsync } from '../lib/app'
import { rupees } from '../lib/format'

export default function Alerts() {
  const { t, lang, user, authReady } = useApp()
  const [form, setForm] = useState({ crop: null, mandi: null, target_price: '', direction: 'above' })
  const [err, setErr] = useState(null)
  const { data, loading, reload } = useAsync(() => (user ? api('/alerts/') : Promise.resolve([])), [user?.id])

  if (authReady && !user) return <Navigate to="/login?next=/alerts" replace />

  const create = async (e) => {
    e.preventDefault()
    setErr(null)
    try {
      await api('/alerts/', {
        method: 'POST',
        body: { crop: form.crop, mandi: form.mandi?.id || null, target_price: Number(form.target_price), direction: form.direction },
      })
      setForm({ ...form, target_price: '' })
      reload()
    } catch (e2) {
      setErr(e2)
    }
  }
  const toggle = async (a) => {
    await api(`/alerts/${a.id}/`, { method: 'PATCH', body: { is_active: !a.is_active } })
    reload()
  }
  const remove = async (a) => {
    await api(`/alerts/${a.id}/`, { method: 'DELETE' })
    reload()
  }

  return (
    <>
      <PageHeader title={t('nav_alerts')} />
      <div className="grid gap-4 md:grid-cols-2">
        <form className="card space-y-3" onSubmit={create}>
          <h2 className="font-bold">{t('createAlert')}</h2>
          <CropSelect value={form.crop} onChange={(crop) => setForm({ ...form, crop })} withPricesOnly={false} />
          <div>
            <span className="label">{t('mandi')}</span>
            {form.mandi ? (
              <div className="flex items-center gap-2">
                <b>{form.mandi.name}</b>
                <button type="button" className="text-sm text-brand-700" onClick={() => setForm({ ...form, mandi: null })}>
                  ✕
                </button>
              </div>
            ) : (
              <MandiPicker crop={form.crop} onPick={(mandi) => setForm({ ...form, mandi })} placeholder={t('anyMandi')} />
            )}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label" htmlFor="dir">
                {t('when')}
              </label>
              <select id="dir" className="input" value={form.direction} onChange={(e) => setForm({ ...form, direction: e.target.value })}>
                <option value="above">{t('above')}</option>
                <option value="below">{t('below')}</option>
              </select>
            </div>
            <div>
              <label className="label" htmlFor="tp">
                {t('targetPrice')}
              </label>
              <input
                id="tp"
                className="input"
                type="number"
                min="1"
                required
                value={form.target_price}
                onChange={(e) => setForm({ ...form, target_price: e.target.value })}
              />
            </div>
          </div>
          {!form.mandi && !user?.home_district && <p className="text-xs text-amber-700">⚠️ {t('completeProfile')}</p>}
          <ErrorBox error={err} />
          <button className="btn-primary w-full" disabled={!form.crop || !form.target_price}>
            {t('createAlert')}
          </button>
        </form>

        <div className="card">
          {loading && <Spinner />}
          {data?.length === 0 && <p className="text-stone-500">{t('noAlerts')}</p>}
          <ul className="space-y-2">
            {(data || []).map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl p-3 ring-1 ring-stone-200">
                <div>
                  <div className="font-semibold">
                    {lang === 'hi' && a.crop_name_hi ? a.crop_name_hi : a.crop_name} {a.direction === 'above' ? '≥' : '≤'} {rupees(a.target_price)}
                  </div>
                  <div className="text-sm text-stone-500">{a.mandi_name || t('anyMandi')}</div>
                </div>
                <div className="flex gap-2">
                  <button onClick={() => toggle(a)} className={`chip py-1 ${a.is_active ? 'bg-brand-100 text-brand-800' : 'bg-stone-100 text-stone-600'}`}>
                    {a.is_active ? t('active') : t('paused')}
                  </button>
                  <button onClick={() => remove(a)} className="chip bg-red-50 py-1 text-red-700">
                    {t('delete')}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </>
  )
}
