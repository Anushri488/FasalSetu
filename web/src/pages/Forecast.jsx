import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import PriceChart from '../components/PriceChart'
import { CropSelect, MandiPicker, StateSelect } from '../components/Selectors'
import { Empty, ErrorBox, PageHeader, Spinner, Stat } from '../components/ui'
import { api } from '../lib/api'
import { useApp, useAsync, usePersistent } from '../lib/app'
import { fmtDate, pct, rupees } from '../lib/format'

const MODEL_NAMES = { random_forest: 'Random Forest', xgboost: 'XGBoost', arima: 'ARIMA', naive_baseline: 'Last price (baseline)' }

export default function Forecast() {
  const { t, lang } = useApp()
  const [params] = useSearchParams()
  const [crop, setCrop] = usePersistent('crop', null)
  const [state, setState] = usePersistent('state', null)
  const [mandi, setMandi] = useState(null)

  useEffect(() => {
    const c = Number(params.get('crop'))
    const m = Number(params.get('mandi'))
    if (c) setCrop(c)
    if (m) api(`/mandis/${m}/`, { auth: false }).then((d) => setMandi(d.mandi))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const { data, error, loading, reload } = useAsync(
    () => (crop && mandi ? api('/prices/forecast/', { params: { crop, mandi: mandi.id }, auth: false }) : Promise.resolve(null)),
    [crop, mandi?.id],
  )
  const s = data?.summary
  const trendTone = s?.trend === 'increasing' ? 'good' : s?.trend === 'decreasing' ? 'bad' : 'default'

  return (
    <>
      <PageHeader title={t('forecastTitle')} subtitle={t('forecastDisclaimer')} />
      <div className="card mb-4 grid gap-3 md:grid-cols-3">
        <CropSelect value={crop} onChange={setCrop} />
        <StateSelect value={state} onChange={setState} />
        <div>
          <span className="label">{t('mandi')}</span>
          {mandi ? (
            <div className="flex items-center gap-2 py-2">
              <b>{mandi.name}</b> <span className="text-sm text-stone-500">{mandi.district}</span>
              <button className="ml-auto text-sm font-semibold text-brand-700" onClick={() => setMandi(null)}>
                {t('override')}
              </button>
            </div>
          ) : (
            <MandiPicker state={state} crop={crop} onPick={setMandi} />
          )}
        </div>
      </div>

      {(!crop || !mandi) && <Empty icon="🔮">{`${t('selectCrop')} + ${t('mandi')}`}</Empty>}
      {loading && crop && mandi && <Spinner />}
      <ErrorBox error={error} onRetry={reload} />

      {data && !loading && (
        <>
          {data.status !== 'ok' ? (
            <div className="card mb-4 bg-amber-50 ring-amber-200">
              <h2 className="font-bold text-amber-900">⚠️ {t('insufficient')}</h2>
              <p className="mt-1 text-amber-900">{data.message}</p>
            </div>
          ) : (
            <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
              <Stat label={`${t('modalPrice')} (${fmtDate(data.last_data_date, lang)})`} value={rupees(s.last_actual)} />
              <Stat
                label={t('next7')}
                value={rupees(s.next_7_day.price)}
                sub={`${t('likelyRange')}: ${rupees(s.next_7_day.lower)} – ${rupees(s.next_7_day.upper)}`}
                tone={trendTone}
              />
              <Stat
                label={t('next15')}
                value={rupees(s.next_15_day.price)}
                sub={`${t('likelyRange')}: ${rupees(s.next_15_day.lower)} – ${rupees(s.next_15_day.upper)}`}
                tone={trendTone}
              />
              <Stat label={t('trend_' + s.trend)} value={pct(s.change_7d_pct)} sub={t('next7')} tone={trendTone} />
            </div>
          )}

          <div className="card mb-4">
            <PriceChart
              height={340}
              series={[
                { label: t('actual'), points: data.history.map((h) => ({ date: h.date, value: h.price })), color: '#15803d' },
                ...(data.predictions.length
                  ? [
                      {
                        label: t('predicted'),
                        // join the predicted line to the last actual point
                        points: [
                          ...(data.history.length ? [{ date: data.history.at(-1).date, value: data.history.at(-1).price }] : []),
                          ...data.predictions.map((p) => ({ date: p.date, value: p.price })),
                        ],
                        band: data.predictions,
                        color: '#d97706',
                        dashed: true,
                      },
                    ]
                  : []),
              ]}
            />
          </div>

          {data.metrics && Object.keys(data.metrics).length > 0 && (
            <div className="card text-sm">
              <h3 className="mb-2 font-semibold">
                {t('model')}: {MODEL_NAMES[data.model] || data.model} · {t('modelError')}: {data.mape?.toFixed(1)}% ({data.data_points} days)
              </h3>
              <table className="w-full max-w-md">
                <thead className="text-stone-500">
                  <tr>
                    <th className="py-1">{t('model')}</th>
                    <th className="text-right">MAPE 15d</th>
                    <th className="text-right">MAPE 7d</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(data.metrics).map(([k, v]) => (
                    <tr key={k} className={`border-t border-stone-100 ${k === data.model ? 'font-bold text-brand-800' : ''}`}>
                      <td className="py-1">{MODEL_NAMES[k] || k}</td>
                      <td className="text-right tabular-nums">{v.mape}%</td>
                      <td className="text-right tabular-nums">{v.mape_7d}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-3 text-xs text-stone-500">{data.disclaimer}</p>
            </div>
          )}
        </>
      )}
    </>
  )
}
