import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import PriceChart, { SERIES_COLORS } from '../components/PriceChart'
import { CropSelect, MandiPicker, StateSelect } from '../components/Selectors'
import { DataNote, Empty, ErrorBox, OfflineNote, PageHeader, Segmented, Spinner, TrendBadge } from '../components/ui'
import { api } from '../lib/api'
import { useApp, useAsync, usePersistent } from '../lib/app'
import { fmtDate, pct, rupees } from '../lib/format'

export default function Trends() {
  const { t, lang } = useApp()
  const [params] = useSearchParams()
  const [crop, setCrop] = usePersistent('crop', null)
  const [state, setState] = usePersistent('state', null)
  const [days, setDays] = usePersistent('trendDays', 30)
  const [mandis, setMandis] = useState([])

  useEffect(() => {
    const c = Number(params.get('crop'))
    const m = Number(params.get('mandi'))
    if (c) setCrop(c)
    if (m) api(`/mandis/${m}/`, { auth: false }).then((d) => setMandis([d.mandi]))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const ids = mandis.map((m) => m.id).join(',')
  const { data, error, loading, reload } = useAsync(
    () =>
      crop && (ids || state)
        ? api('/prices/history/', { params: { crop, mandi: ids, state: ids ? undefined : state, days }, auth: false })
        : Promise.resolve(null),
    [crop, ids, state, days],
  )

  const series = (data?.mandis || []).map((m) => ({
    label: m.name,
    points: m.series.map((s) => ({ date: s.date, value: s.modal })),
  }))
  const lastDate = data?.mandis.flatMap((m) => m.series.map((s) => s.date)).sort().pop()

  return (
    <>
      <PageHeader title={t('nav_trends')}>
        {crop && mandis.length === 1 && (
          <Link to={`/forecast?crop=${crop}&mandi=${mandis[0].id}`} className="btn-ghost">
            🔮 {t('nav_forecast')}
          </Link>
        )}
      </PageHeader>

      <div className="card mb-4 grid gap-3 md:grid-cols-3">
        <CropSelect value={crop} onChange={setCrop} />
        <StateSelect value={state} onChange={setState} />
        <div>
          <span className="label">{t('compareMandis')}</span>
          <MandiPicker state={state} crop={crop} exclude={mandis.map((m) => m.id)} onPick={(m) => mandis.length < 4 && setMandis([...mandis, m])} />
        </div>
        <div className="flex flex-wrap items-center gap-2 md:col-span-3">
          {mandis.map((m, i) => (
            <span key={m.id} className="chip gap-1 py-1 text-sm text-white" style={{ background: SERIES_COLORS[i] }}>
              {m.name}
              <button aria-label="remove" onClick={() => setMandis(mandis.filter((x) => x.id !== m.id))}>
                ✕
              </button>
            </span>
          ))}
          {!mandis.length && state && <span className="text-sm text-stone-500">{t('stateAverage')}</span>}
          <div className="ml-auto">
            <Segmented
              value={days}
              onChange={setDays}
              options={[
                [7, t('days7')],
                [30, t('days30')],
                [90, t('days90')],
                [180, t('days180')],
                [365, t('days365')],
              ]}
            />
          </div>
        </div>
      </div>

      {(!crop || (!mandis.length && !state)) && <Empty icon="📈">{`${t('selectCrop')} + ${t('state')} / ${t('mandi')}`}</Empty>}
      {loading && crop && <Spinner />}
      <ErrorBox error={error} onRetry={reload} />
      <OfflineNote data={data} />

      {data && !loading && (
        <>
          <div className="card mb-4">
            {series.every((s) => s.points.length === 0) ? <Empty>{t('noData')}</Empty> : <PriceChart series={series} height={340} />}
            <DataNote lastUpdated={lastDate} />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            {data.mandis.map((m, i) =>
              m.stats ? (
                <div key={m.id ?? 'state'} className="card" style={{ borderTop: `4px solid ${SERIES_COLORS[i]}` }}>
                  <div className="flex items-center justify-between">
                    <h2 className="text-lg font-bold">{m.name}</h2>
                    <TrendBadge direction={m.stats.direction} value={m.stats.change_pct} />
                  </div>
                  <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
                    <div>
                      <dt className="text-stone-500">{t('modalPrice')}</dt>
                      <dd className="text-xl font-bold tabular-nums">{rupees(m.stats.last)}</dd>
                    </div>
                    <div>
                      <dt className="text-stone-500">{t('average')}</dt>
                      <dd className="text-xl font-bold tabular-nums">{rupees(m.stats.average)}</dd>
                    </div>
                    <div>
                      <dt className="text-stone-500">{t('recordHigh')}</dt>
                      <dd className="font-semibold text-brand-700 tabular-nums">
                        {rupees(m.stats.highest)} <span className="text-xs font-normal text-stone-500">{fmtDate(m.stats.highest_date, lang)}</span>
                      </dd>
                    </div>
                    <div>
                      <dt className="text-stone-500">{t('recordLow')}</dt>
                      <dd className="font-semibold text-red-700 tabular-nums">
                        {rupees(m.stats.lowest)} <span className="text-xs font-normal text-stone-500">{fmtDate(m.stats.lowest_date, lang)}</span>
                      </dd>
                    </div>
                  </dl>
                  <table className="mt-4 w-full text-sm">
                    <thead className="text-stone-500">
                      <tr>
                        <th className="py-1">{t('period')}</th>
                        <th className="text-right">{t('average')}</th>
                        <th className="text-right">{t('change')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[
                        ['7', 'days7'],
                        ['30', 'days30'],
                        ['90', 'days90'],
                        ['180', 'days180'],
                      ].map(([k, label]) =>
                        m.periods[k] ? (
                          <tr key={k} className="border-t border-stone-100">
                            <td className="py-1">{t(label)}</td>
                            <td className="text-right tabular-nums">{rupees(m.periods[k].average)}</td>
                            <td className={`text-right font-semibold tabular-nums ${m.periods[k].change_pct >= 0 ? 'text-brand-700' : 'text-red-700'}`}>
                              {pct(m.periods[k].change_pct)}
                            </td>
                          </tr>
                        ) : null,
                      )}
                    </tbody>
                  </table>
                </div>
              ) : null,
            )}
          </div>
        </>
      )}
    </>
  )
}
