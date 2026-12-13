import { useApp } from '../lib/app'
import { fmtDate } from '../lib/format'

export function Spinner({ label }) {
  const { t } = useApp()
  return (
    <div className="flex items-center gap-3 py-8 text-stone-500" role="status">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-brand-600 border-t-transparent" />
      {label || t('loading')}
    </div>
  )
}

export function ErrorBox({ error, onRetry }) {
  const { t } = useApp()
  if (!error) return null
  return (
    <div className="my-3 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-red-50 p-3 text-red-800 ring-1 ring-red-200" role="alert">
      <span>{error.message || String(error)}</span>
      {onRetry && (
        <button className="btn-ghost py-1.5 text-sm" onClick={onRetry}>
          {t('retry')}
        </button>
      )}
    </div>
  )
}

export function Empty({ children, icon = '🌾' }) {
  return (
    <div className="flex flex-col items-center gap-2 py-10 text-center text-stone-500">
      <span className="text-4xl" aria-hidden>
        {icon}
      </span>
      <p className="max-w-md">{children}</p>
    </div>
  )
}

export function PageHeader({ title, subtitle, children }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold text-brand-900 sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 text-stone-600">{subtitle}</p>}
      </div>
      {children}
    </div>
  )
}

export function Stat({ label, value, sub, tone = 'default' }) {
  const tones = { default: 'text-stone-900', good: 'text-brand-700', bad: 'text-red-700', warn: 'text-amber-700' }
  return (
    <div className="rounded-xl bg-stone-50 p-3 ring-1 ring-stone-200">
      <div className="text-xs font-medium tracking-wide text-stone-500 uppercase">{label}</div>
      <div className={`mt-1 text-xl font-bold tabular-nums ${tones[tone]}`}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-stone-500">{sub}</div>}
    </div>
  )
}

export function OfflineNote({ data }) {
  const { t, lang } = useApp()
  if (!data?._offline) return null
  return (
    <div className="mb-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900 ring-1 ring-amber-200">
      📶 {t('offline')} {fmtDate(new Date(data._cachedAt).toISOString(), lang)}
    </div>
  )
}

export function DataNote({ lastUpdated, demo }) {
  const { t, lang } = useApp()
  return (
    <p className="mt-3 flex flex-wrap items-center gap-2 text-xs text-stone-500">
      {demo && <span className="chip bg-amber-100 text-amber-800">{t('demoData')}</span>}
      {lastUpdated && (
        <span>
          {t('lastUpdated')}: <b>{fmtDate(lastUpdated, lang)}</b> ·
        </span>
      )}
      <span>{t('dataNote')}</span>
    </p>
  )
}

export function AgeBadge({ days }) {
  const { t } = useApp()
  if (days === null || days === undefined) return null
  const cls = days <= 1 ? 'bg-brand-100 text-brand-800' : days <= 5 ? 'bg-stone-100 text-stone-700' : 'bg-amber-100 text-amber-800'
  return <span className={`chip ${cls}`}>{days === 0 ? t('today') : `${days} ${t('daysOld')}`}</span>
}

export function TrendBadge({ direction, value }) {
  const { t } = useApp()
  const map = {
    up: ['▲', 'bg-brand-100 text-brand-800', t('rising')],
    down: ['▼', 'bg-red-100 text-red-800', t('falling')],
    stable: ['●', 'bg-stone-100 text-stone-700', t('stable')],
  }
  const [icon, cls, label] = map[direction] || map.stable
  return (
    <span className={`chip ${cls}`}>
      {icon} {value !== undefined && value !== null ? `${value > 0 ? '+' : ''}${value}%` : label}
    </span>
  )
}

export function Segmented({ value, onChange, options }) {
  return (
    <div className="inline-flex flex-wrap rounded-xl bg-stone-100 p-1" role="radiogroup">
      {options.map(([v, label]) => (
        <button
          key={v}
          role="radio"
          aria-checked={value === v}
          onClick={() => onChange(v)}
          className={`rounded-lg px-3 py-1.5 text-sm font-semibold transition ${value === v ? 'bg-white text-brand-800 shadow-sm' : 'text-stone-600 hover:text-stone-900'}`}
        >
          {label}
        </button>
      ))}
    </div>
  )
}
