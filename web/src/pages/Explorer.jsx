import { useState } from 'react'
import { Link } from 'react-router-dom'
import FavoriteButton from '../components/FavoriteButton'
import { CropSelect, DistrictSelect, StateSelect } from '../components/Selectors'
import { AgeBadge, DataNote, Empty, ErrorBox, OfflineNote, PageHeader, Spinner, Stat } from '../components/ui'
import { api } from '../lib/api'
import { useApp, useAsync, usePersistent } from '../lib/app'
import { fmtDate, rupees } from '../lib/format'
import { cropLabel } from '../lib/strings'

export default function Explorer() {
  const { t, lang } = useApp()
  const [crop, setCrop] = usePersistent('crop', null)
  const [state, setState] = usePersistent('state', null)
  const [district, setDistrict] = useState(null)
  const [sort, setSort] = useState('modal_desc')
  const [search, setSearch] = useState('')

  const { data, error, loading, reload } = useAsync(
    () => (crop ? api('/prices/', { params: { crop, state, district, sort }, auth: false }) : Promise.resolve(null)),
    [crop, state, district, sort],
  )
  const q = search.trim().toLowerCase()
  const rows = (data?.prices || []).filter(
    (r) => !q || r.market.toLowerCase().includes(q) || r.district.toLowerCase().includes(q) || r.variety.toLowerCase().includes(q),
  )
  const best = rows.length ? Math.max(...rows.map((r) => r.modal_price)) : null
  const demo = rows.some((r) => r.source === 'demo')

  return (
    <>
      <PageHeader title={t('nav_prices')} subtitle={t('tagline')} />

      <div className="card mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <CropSelect value={crop} onChange={setCrop} />
        <StateSelect
          value={state}
          onChange={(s) => {
            setState(s)
            setDistrict(null)
          }}
        />
        <DistrictSelect state={state} crop={crop} value={district} onChange={setDistrict} />
        <div>
          <label className="label" htmlFor="sort">
            {t('sortBy')}
          </label>
          <select id="sort" className="input" value={sort} onChange={(e) => setSort(e.target.value)}>
            {['modal_desc', 'modal_asc', 'date', 'name'].map((s) => (
              <option key={s} value={s}>
                {t('sort_' + s)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {!crop && <Empty icon="🌾">{t('selectCrop')}</Empty>}
      {crop && loading && <Spinner />}
      <ErrorBox error={error} onRetry={reload} />
      <OfflineNote data={data} />

      {crop && data && !loading && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label={t('crop')} value={cropLabel(data.crop, lang)} />
            <Stat label={t('highest')} value={rupees(data.summary.highest)} sub={t('perQuintal')} tone="good" />
            <Stat label={t('average')} value={rupees(data.summary.average)} sub={t('perQuintal')} />
            <Stat label={t('lowest')} value={rupees(data.summary.lowest)} sub={t('perQuintal')} tone="bad" />
          </div>

          <div className="card">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <input
                className="input max-w-sm"
                placeholder={t('search')}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label={t('search')}
              />
              <span className="text-sm text-stone-500">
                {rows.length} {t('mandis')}
              </span>
            </div>

            {rows.length === 0 ? (
              <Empty>{t('noData')}</Empty>
            ) : (
              <>
                {/* Mobile: cards */}
                <ul className="space-y-2 md:hidden">
                  {rows.map((r, i) => (
                    <li key={i} className={`rounded-xl p-3 ring-1 ${r.modal_price === best ? 'bg-brand-50 ring-brand-300' : 'ring-stone-200'}`}>
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="font-semibold">
                            {r.market} <FavoriteButton mandiId={r.mandi_id} />
                          </div>
                          <div className="text-sm text-stone-500">
                            {r.district}
                            {r.variety && ` · ${r.variety}`}
                          </div>
                        </div>
                        <div className="text-right">
                          <div className="text-xl font-bold text-brand-800 tabular-nums">{rupees(r.modal_price)}</div>
                          <div className="text-xs text-stone-500">{t('perQuintal')}</div>
                        </div>
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-stone-600">
                        <span>
                          {t('minPrice')} {rupees(r.min_price)}
                        </span>
                        <span>
                          {t('maxPrice')} {rupees(r.max_price)}
                        </span>
                        <AgeBadge days={r.days_old} />
                      </div>
                      <div className="mt-2 flex gap-3 text-sm font-semibold text-brand-700">
                        <Link to={`/trends?crop=${crop}&mandi=${r.mandi_id}`}>📈 {t('nav_trends')}</Link>
                        <Link to={`/profit?crop=${crop}&mandi=${r.mandi_id}`}>🧮 {t('nav_profit')}</Link>
                      </div>
                    </li>
                  ))}
                </ul>

                {/* Desktop: table */}
                <div className="hidden overflow-x-auto md:block">
                  <table className="w-full text-sm">
                    <thead className="border-b border-stone-200 text-stone-600">
                      <tr>
                        <th className="py-2 pr-2">{t('mandi')}</th>
                        <th className="pr-2">{t('district')}</th>
                        <th className="pr-2">{t('variety')}</th>
                        <th className="pr-2 text-right">{t('minPrice')}</th>
                        <th className="pr-2 text-right">{t('maxPrice')}</th>
                        <th className="pr-2 text-right">{t('modalPrice')}</th>
                        <th className="pr-2">{t('priceDate')}</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r, i) => (
                        <tr key={i} className={`border-b border-stone-100 ${r.modal_price === best ? 'bg-brand-50' : ''}`}>
                          <td className="py-2 pr-2 font-medium">
                            <FavoriteButton mandiId={r.mandi_id} /> {r.market}
                          </td>
                          <td className="pr-2">{r.district}</td>
                          <td className="pr-2 text-stone-600">{r.variety || '—'}</td>
                          <td className="pr-2 text-right tabular-nums">{rupees(r.min_price)}</td>
                          <td className="pr-2 text-right tabular-nums">{rupees(r.max_price)}</td>
                          <td className="pr-2 text-right font-bold text-brand-800 tabular-nums">{rupees(r.modal_price)}</td>
                          <td className="pr-2 whitespace-nowrap">
                            {fmtDate(r.date, lang)} <AgeBadge days={r.days_old} />
                          </td>
                          <td className="whitespace-nowrap">
                            <Link className="mr-2 text-brand-700 hover:underline" to={`/trends?crop=${crop}&mandi=${r.mandi_id}`} title={t('nav_trends')}>
                              📈
                            </Link>
                            <Link className="text-brand-700 hover:underline" to={`/profit?crop=${crop}&mandi=${r.mandi_id}`} title={t('nav_profit')}>
                              🧮
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            <DataNote lastUpdated={data.last_updated} demo={demo} />
          </div>
        </>
      )}
    </>
  )
}
