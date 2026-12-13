import {
  CategoryScale, Chart as ChartJS, Filler, Legend, LinearScale, LineElement, PointElement, Tooltip,
} from 'chart.js'
import { Line } from 'react-chartjs-2'
import { useApp } from '../lib/app'
import { fmtShortDate, rupees } from '../lib/format'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Filler, Tooltip, Legend)

export const SERIES_COLORS = ['#15803d', '#2563eb', '#d97706', '#9333ea', '#dc2626', '#0891b2']

/**
 * series: [{ label, points: [{date, value}], color?, dashed?, band?: [{date, lower, upper}] }]
 */
export default function PriceChart({ series, height = 300 }) {
  const { lang } = useApp()
  const dates = [...new Set(series.flatMap((s) => [...s.points.map((p) => p.date), ...(s.band || []).map((b) => b.date)]))].sort()
  const datasets = []
  series.forEach((s, i) => {
    const color = s.color || SERIES_COLORS[i % SERIES_COLORS.length]
    const byDate = Object.fromEntries(s.points.map((p) => [p.date, p.value]))
    if (s.band) {
      const lo = Object.fromEntries(s.band.map((b) => [b.date, b.lower]))
      const hi = Object.fromEntries(s.band.map((b) => [b.date, b.upper]))
      datasets.push({
        label: `${s.label} (low)`, data: dates.map((d) => lo[d] ?? null), borderWidth: 0, pointRadius: 0,
        _band: true, spanGaps: true,
      })
      datasets.push({
        label: `${s.label} (high)`, data: dates.map((d) => hi[d] ?? null), borderWidth: 0, pointRadius: 0,
        backgroundColor: color + '22', fill: '-1', _band: true, spanGaps: true,
      })
    }
    datasets.push({
      label: s.label,
      data: dates.map((d) => byDate[d] ?? null),
      borderColor: color,
      backgroundColor: color,
      borderDash: s.dashed ? [6, 4] : [],
      borderWidth: 2.5,
      pointRadius: dates.length > 60 ? 0 : 2,
      pointHoverRadius: 5,
      tension: 0.25,
      spanGaps: true,
    })
  })

  return (
    <div style={{ height }}>
      <Line
        data={{ labels: dates, datasets }}
        options={{
          maintainAspectRatio: false,
          interaction: { mode: 'index', intersect: false },
          plugins: {
            legend: { labels: { filter: (item, data) => !data.datasets[item.datasetIndex]._band, usePointStyle: true, boxHeight: 6 } },
            tooltip: {
              filter: (item) => !item.dataset._band,
              callbacks: {
                title: (items) => fmtShortDate(items[0].label, lang),
                label: (item) => `${item.dataset.label}: ${rupees(item.raw)}`,
              },
            },
          },
          scales: {
            x: { ticks: { maxTicksLimit: 8, callback: (_, i) => fmtShortDate(dates[i], lang) }, grid: { display: false } },
            y: { ticks: { callback: (v) => rupees(v) }, grid: { color: '#e7e5e4' } },
          },
        }}
      />
    </div>
  )
}
