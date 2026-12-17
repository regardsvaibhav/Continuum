export const fmt = (n, d = 0) =>
  n === null || n === undefined || Number.isNaN(n) ? '—'
    : Number(n).toLocaleString('en-IN', { maximumFractionDigits: d, minimumFractionDigits: 0 })

export const units = (n) => `${fmt(n)} units`

export function dayLabel(t) {
  if (t === null || t === undefined) return '—'
  if (Math.abs(t - Math.round(t)) < 1e-6) return `day ${Math.round(t)}`
  return `day ${fmt(t, 2)}`
}

export function hoursLabel(h) {
  if (!h) return '0 h'
  if (h < 48) return `${fmt(h, 0)} h`
  return `${fmt(h / 24, 1)} days`
}

export function minutesLabel(m) {
  if (m === null || m === undefined) return '—'
  if (m < 120) return `${m} min`
  return `${fmt(m / 60, 1)} h`
}

export const STATUS = {
  ok: { label: 'Covered', color: '#0aac23', icon: '✓' },
  warning: { label: 'Reserve at risk', color: '#fbb315', icon: '!' },
  critical: { label: 'Runs out before delivery', color: '#dc3c3d', icon: '✕' },
  store: { label: 'Store', color: '#666666', icon: '■' },
}

export const REASONS = {
  route_closed: 'Route closed',
  lot_on_hold: 'Lot on hold',
  expires_before_use: 'Expires before use',
  no_surplus: 'No surplus after own needs',
  arrives_after_deadline: 'Arrives after reserve deadline',
  scheduled_delivery: 'Scheduled delivery — keep it',
}

export const SERVICES_COLOR = '#666666'

export function rid() {
  return (crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2)).slice(0, 13)
}
