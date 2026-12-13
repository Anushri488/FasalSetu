const inr = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })

export const rupees = (v) => (v === null || v === undefined || Number.isNaN(v) ? '—' : `₹${inr.format(Math.round(v))}`)
export const num = (v) => (v === null || v === undefined ? '—' : inr.format(v))

export function fmtDate(iso, lang = 'en') {
  if (!iso) return '—'
  const d = new Date(iso.length === 10 ? iso + 'T00:00:00' : iso)
  return d.toLocaleDateString(lang === 'hi' ? 'hi-IN' : 'en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function fmtShortDate(iso, lang = 'en') {
  const d = new Date(iso + 'T00:00:00')
  return d.toLocaleDateString(lang === 'hi' ? 'hi-IN' : 'en-IN', { day: 'numeric', month: 'short' })
}

export function fmtDuration(min, t) {
  if (min === null || min === undefined) return '—'
  if (min < 60) return `${min} ${t('min')}`
  const h = Math.floor(min / 60)
  const m = min % 60
  return m ? `${h} ${t('hr')} ${m} ${t('min')}` : `${h} ${t('hr')}`
}

export function pct(v) {
  if (v === null || v === undefined) return '—'
  return `${v > 0 ? '+' : ''}${v}%`
}
