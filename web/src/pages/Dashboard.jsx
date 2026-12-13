import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { CropSelect } from '../components/Selectors'
import { AgeBadge, Empty, ErrorBox, OfflineNote, Spinner, TrendBadge } from '../components/ui'
import { api } from '../lib/api'
import { useApp, useAsync } from '../lib/app'
import { fmtDate, rupees } from '../lib/format'
import { cropLabel } from '../lib/strings'

function Section({ title, action, children }) {
  return (
    <section className="card">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-lg font-bold text-brand-900">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

export default function Dashboard() {
  const { t, lang, user, authReady } = useApp()
  const [adding, setAdding] = useState(false)
  const { data, error, loading, reload } = useAsync(() => (user ? api('/dashboard/') : Promise.resolve(null)), [user?.id])

  if (authReady && !user) return <Navigate to="/login?next=/dashboard" replace />
  if (loading || !authReady) return <Spinner />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return null

  const addCrop = async (id) => {
    if (!id) return
    await api('/me/crops/', { method: 'POST', body: { crop: id } })
    setAdding(false)
    reload()
  }
  const removeCrop = async (id) => {
    await api(`/me/crops/${id}/`, { method: 'DELETE' })
    reload()
  }
  const readAll = async () => {
    await api('/notifications/read_all/', { method: 'POST' })
    reload()
  }

  return (
    <div className="space-y-4">
      <OfflineNote data={data} />
      <div>
        <h1 className="text-2xl font-bold text-brand-900 sm:text-3xl">
          {t('hello')}, {data.user.name} 🙏
        </h1>
        <p className="text-stone-600">
          {[data.user.village, data.user.district, data.user.state].filter(Boolean).join(', ')}
          {data.last_price_date && ` · ${t('lastUpdated')}: ${fmtDate(data.last_price_date, lang)}`}
        </p>
      </div>

      {!data.user.has_location && (
        <Link to="/profile" className="block rounded-xl bg-amber-50 p-3 text-amber-900 ring-1 ring-amber-200">
          📍 {t('completeProfile')} →
        </Link>
      )}

      {data.notifications.length > 0 && (
        <Section
          title={`🔔 ${t('notifications')} (${data.unread_count})`}
          action={
            <button className="text-sm font-semibold text-brand-700" onClick={readAll}>
              {t('markAllRead')}
            </button>
          }
        >
          <ul className="space-y-2">
            {data.notifications.map((n) => (
              <li key={n.id} className="rounded-xl bg-brand-50 p-3">
                <div className="font-semibold">{n.title}</div>
                <div className="text-sm text-stone-600">{n.body}</div>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {data.recommendations.length > 0 && (
        <Section title={`💡 ${t('recommendations')}`}>
          <div className="grid gap-3 md:grid-cols-3">
            {data.recommendations.map((r) => (
              <div key={r.crop.id} className="rounded-xl bg-brand-800 p-4 text-white">
                <div className="text-sm opacity-80">
                  {cropLabel(r.crop, lang)} · {r.quantity} qtl
                </div>
                <div className="mt-1 text-2xl font-bold">{r.best.mandi}</div>
                <div className="text-sm">
                  {rupees(r.best.modal_price)}/qtl · {r.best.distance_km} {t('km')}
                </div>
                <div className="mt-2 text-sm">
                  {t('netPerQuintal')}: <b>{rupees(r.best.net_per_quintal)}</b>
                </div>
                {r.gain_vs_nearest > 0 && (
                  <div className="mt-2 rounded-lg bg-white/15 px-2 py-1 text-sm">
                    +{rupees(r.gain_vs_nearest)} {t('moreThanNearest')} ({r.nearest_mandi})
                  </div>
                )}
                <Link to={`/profit?crop=${r.crop.id}&mandi=${r.best.mandi_id}`} className="mt-3 inline-block text-sm font-semibold text-amber-200 underline">
                  {t('nav_profit')} →
                </Link>
              </div>
            ))}
          </div>
        </Section>
      )}

      <Section
        title={`🌾 ${t('myCrops')}`}
        action={
          <button className="btn-ghost py-1.5 text-sm" onClick={() => setAdding(!adding)}>
            + {t('addCrop')}
          </button>
        }
      >
        {adding && (
          <div className="mb-3 max-w-sm">
            <CropSelect value={null} onChange={addCrop} withPricesOnly={false} id="addcrop" />
          </div>
        )}
        {data.crops.length === 0 && <Empty>{t('addCrop')}</Empty>}
        <div className="grid gap-3 md:grid-cols-2">
          {data.crops.map((c) => (
            <div key={c.crop.id} className="rounded-xl p-3 ring-1 ring-stone-200">
              <div className="flex items-center justify-between">
                <h3 className="font-bold">{cropLabel(c.crop, lang)}</h3>
                <div className="flex items-center gap-2">
                  {c.state_trend?.change_pct !== null && c.state_trend && (
                    <TrendBadge direction={c.state_trend.change_pct > 1 ? 'up' : c.state_trend.change_pct < -1 ? 'down' : 'stable'} value={c.state_trend.change_pct} />
                  )}
                  <button className="text-sm text-stone-400 hover:text-red-600" onClick={() => removeCrop(c.crop.id)} aria-label={t('delete')}>
                    ✕
                  </button>
                </div>
              </div>
              {c.best_in_state && (
                <p className="mt-1 text-sm">
                  {t('bestInState')}: <b className="text-brand-800">{rupees(c.best_in_state.modal_price)}</b> @ {c.best_in_state.market}{' '}
                  <AgeBadge days={c.best_in_state.days_old} />
                </p>
              )}
              {c.state_trend && (
                <p className="text-sm text-stone-500">
                  {t('average')}: {rupees(c.state_trend.average)} ({t('weekChange')})
                </p>
              )}
              {c.favorite_prices.length > 0 && (
                <ul className="mt-2 space-y-1 text-sm">
                  {c.favorite_prices.map((p, i) => (
                    <li key={i} className="flex justify-between border-t border-stone-100 pt-1">
                      <span>⭐ {p.market}</span>
                      <span className="font-semibold tabular-nums">{rupees(p.modal_price)}</span>
                    </li>
                  ))}
                </ul>
              )}
              <div className="mt-2 flex gap-3 text-sm font-semibold text-brand-700">
                <Link to={`/?crop=${c.crop.id}`} onClick={() => localStorage.setItem('fs_pref:crop', c.crop.id)}>
                  💰 {t('nav_prices')}
                </Link>
                <Link to={`/trends?crop=${c.crop.id}`}>📈 {t('nav_trends')}</Link>
              </div>
            </div>
          ))}
        </div>
      </Section>

      <div className="grid gap-4 md:grid-cols-2">
        <Section title={`⭐ ${t('favoriteMandis')}`}>
          {data.favorites.length === 0 ? (
            <p className="text-sm text-stone-500">☆ → {t('addFavorite')} ({t('nav_prices')} / {t('nav_nearby')})</p>
          ) : (
            <ul className="space-y-1">
              {data.favorites.map((m) => (
                <li key={m.id} className="flex justify-between border-b border-stone-100 py-1">
                  <span className="font-medium">{m.name}</span>
                  <span className="text-sm text-stone-500">{m.district}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title={`📍 ${t('nearbyMarkets')}`}>
          {data.nearby.length === 0 ? (
            <p className="text-sm text-stone-500">{t('completeProfile')}</p>
          ) : (
            <ul className="space-y-1">
              {data.nearby.map((m) => (
                <li key={m.id} className="flex justify-between border-b border-stone-100 py-1">
                  <span className="font-medium">{m.name}</span>
                  <span className="text-sm text-stone-500 tabular-nums">
                    {m.distance_km} {t('km')}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section
          title={`🔔 ${t('nav_alerts')}`}
          action={
            <Link to="/alerts" className="text-sm font-semibold text-brand-700">
              {t('createAlert')} →
            </Link>
          }
        >
          {data.alerts.length === 0 ? (
            <p className="text-sm text-stone-500">{t('noAlerts')}</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {data.alerts.map((a) => (
                <li key={a.id} className="border-b border-stone-100 py-1">
                  {lang === 'hi' && a.crop_name_hi ? a.crop_name_hi : a.crop_name} {a.direction === 'above' ? '≥' : '≤'} {rupees(a.target_price)}
                  {a.mandi_name ? ` @ ${a.mandi_name}` : ''}
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title={`💾 ${t('savedComparisons')}`}>
          {data.comparisons.length === 0 ? (
            <p className="text-sm text-stone-500">—</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {data.comparisons.map((c) => (
                <li key={c.id} className="border-b border-stone-100 pb-1">
                  <div className="font-medium">{c.title}</div>
                  {c.result?.recommendation && (
                    <div className="text-stone-600">
                      → {c.result.recommendation.mandi}: {rupees(c.result.recommendation.net_realization)}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </div>
  )
}
