import { useMemo, useRef, useState } from 'react'

/** value of a piecewise-linear series at x (post-jump value at a discontinuity) */
export function valueAt(points, x) {
  if (!points.length) return null
  if (x < points[0].x) return null
  let best = null
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i], b = points[i + 1]
    if (x >= a.x && x <= b.x) {
      if (b.x === a.x) { best = b.y; continue }
      best = a.y + (b.y - a.y) * ((x - a.x) / (b.x - a.x))
      if (x < b.x) return best
    }
  }
  if (best !== null) return best
  return x >= points[points.length - 1].x ? points[points.length - 1].y : null
}

function ticks(min, max, count = 5) {
  const span = max - min || 1
  const step0 = span / count
  const mag = Math.pow(10, Math.floor(Math.log10(step0)))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= count) || mag * 10
  const out = []
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) out.push(+v.toFixed(6))
  return out
}

export default function LineChart({
  series, refLines = [], vLines = [], band = null, markers = [], height = 280,
  xMax, yMin, yMax, formatX = (x) => x, formatY = (y) => y, xTitle, yTitle, tableCaption,
}) {
  const W = 760, H = height, M = { l: 58, r: 92, t: 14, b: 38 }
  const iw = W - M.l - M.r, ih = H - M.t - M.b
  const wrap = useRef(null)
  const [hx, setHx] = useState(null)
  const [showTable, setShowTable] = useState(false)

  const allY = series.flatMap((s) => s.points.map((p) => p.y)).concat(refLines.map((r) => r.y))
  const X1 = xMax ?? Math.max(...series.flatMap((s) => s.points.map((p) => p.x)), 1)
  const Y0 = yMin ?? Math.min(0, ...allY)
  const Y1 = yMax ?? Math.max(...allY, 1) * 1.08
  const sx = (x) => M.l + (x / X1) * iw
  const sy = (y) => M.t + ih - ((y - Y0) / (Y1 - Y0)) * ih
  const xt = useMemo(() => ticks(0, X1, 8), [X1])
  const yt = useMemo(() => ticks(Y0, Y1, 5), [Y0, Y1])

  const path = (pts) => pts.map((p, i) => `${i ? 'L' : 'M'}${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`).join('')

  // direct labels at line ends, nudged apart
  const ends = series.map((s) => {
    const last = s.points[s.points.length - 1] || { x: X1, y: 0 }
    return { s, y: sy(last.y), x: last.x < X1 * 0.92 ? sx(last.x) + 8 : M.l + iw + 8 }
  })
    .sort((a, b) => a.y - b.y)
  for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 14) ends[i].y = ends[i - 1].y + 14

  const onMove = (e) => {
    const r = e.currentTarget.getBoundingClientRect()
    const px = ((e.clientX - r.left) / r.width) * W
    const x = Math.min(Math.max((px - M.l) / iw * X1, 0), X1)
    setHx(x)
  }
  const hover = hx === null ? null : series.map((s) => ({ s, y: valueAt(s.points, hx) })).filter((h) => h.y !== null)

  return (
    <div className="chart" ref={wrap}>
      <div className="row spread">
        <div className="legend">
          {series.map((s) => (
            <span key={s.id}><i style={{ background: s.color, height: s.dash ? 2 : 3, backgroundImage: s.dash ? 'none' : undefined }} />{s.label}</span>
          ))}
          {refLines.map((r) => <span key={r.label}><i style={{ background: '#666', height: 1 }} />{r.label}</span>)}
        </div>
        <button className="btn sm" onClick={() => setShowTable(!showTable)}>{showTable ? 'Chart' : 'Table'}</button>
      </div>
      {showTable ? (
        <div style={{ maxHeight: height, overflow: 'auto' }}>
          <table>
            <caption className="muted small" style={{ textAlign: 'left' }}>{tableCaption}</caption>
            <thead><tr><th>{xTitle}</th>{series.map((s) => <th key={s.id} className="num">{s.label}</th>)}</tr></thead>
            <tbody>
              {xt.map((x) => (
                <tr key={x}><td>{formatX(x)}</td>{series.map((s) => {
                  const v = valueAt(s.points, x)
                  return <td key={s.id} className="num">{v === null ? '—' : formatY(v)}</td>
                })}</tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <svg viewBox={`0 0 ${W} ${H}`} onMouseMove={onMove} onMouseLeave={() => setHx(null)} role="img"
          aria-label={tableCaption}>
          {band && <rect x={M.l} width={iw} y={sy(band.y1)} height={sy(band.y0) - sy(band.y1)} fill="#00b894" opacity="0.07" />}
          {yt.map((y) => (
            <g key={y}>
              <line x1={M.l} x2={M.l + iw} y1={sy(y)} y2={sy(y)} stroke="var(--grid)" />
              <text x={M.l - 8} y={sy(y) + 4} textAnchor="end" fontSize="11" fill="var(--text-secondary)" className="tabular">{formatY(y)}</text>
            </g>
          ))}
          {xt.map((x) => (
            <text key={x} x={sx(x)} y={M.t + ih + 18} textAnchor="middle" fontSize="11" fill="var(--text-secondary)">{formatX(x)}</text>
          ))}
          <line x1={M.l} x2={M.l + iw} y1={sy(Math.max(Y0, 0))} y2={sy(Math.max(Y0, 0))} stroke="var(--axis)" />
          {xTitle && <text x={M.l + iw / 2} y={H - 4} textAnchor="middle" fontSize="11" fill="var(--text-secondary)">{xTitle}</text>}
          {yTitle && <text x={12} y={M.t + ih / 2} transform={`rotate(-90 12 ${M.t + ih / 2})`} textAnchor="middle" fontSize="11" fill="var(--text-secondary)">{yTitle}</text>}
          {refLines.map((r) => (
            <g key={r.label}>
              <line x1={M.l} x2={M.l + iw} y1={sy(r.y)} y2={sy(r.y)} stroke="#666" strokeDasharray="5 4" strokeWidth="1" />
              <text x={M.l + 4} y={sy(r.y) - 5} fontSize="11" fill="var(--text-secondary)">{r.label}</text>
            </g>
          ))}
          {vLines.map((v) => (
            <g key={v.label}>
              <line x1={sx(v.x)} x2={sx(v.x)} y1={M.t} y2={M.t + ih} stroke={v.color || '#999'} strokeDasharray="2 3" />
              <text x={sx(v.x) + 4} y={M.t + 10 + (v.row || 0) * 13} fontSize="11" fill="var(--text-secondary)">{v.label}</text>
            </g>
          ))}
          {series.map((s) => (
            <path key={s.id} d={path(s.points)} fill="none" stroke={s.color} strokeWidth="2"
              strokeDasharray={s.dash ? '6 4' : undefined} strokeLinejoin="round" strokeLinecap="round" />
          ))}
          {markers.map((m, i) => (
            <g key={i}>
              <circle cx={sx(m.x)} cy={sy(m.y)} r="5" fill={m.color} stroke="#fff" strokeWidth="2" />
              {m.label && <text x={sx(m.x) + (m.anchor === 'end' ? -9 : 9)} y={sy(m.y) - 8} fontSize="11" textAnchor={m.anchor || 'start'} fill="var(--text-primary)" fontWeight="600">{m.label}</text>}
            </g>
          ))}
          {ends.map(({ s, y, x }) => (
            <text key={s.id} x={x} y={y + 4} fontSize="11" fill="var(--text-primary)">{s.short || s.label}</text>
          ))}
          {hx !== null && (
            <g>
              <line x1={sx(hx)} x2={sx(hx)} y1={M.t} y2={M.t + ih} stroke="#191919" strokeOpacity=".35" />
              {hover.map(({ s, y }) => <circle key={s.id} cx={sx(hx)} cy={sy(y)} r="4" fill={s.color} stroke="#fff" strokeWidth="2" />)}
            </g>
          )}
          <rect x={M.l} y={M.t} width={iw} height={ih} fill="transparent" />
        </svg>
      )}
      {!showTable && hx !== null && hover.length > 0 && (
        <div className="tt" style={{ left: `${(sx(hx) / W) * 100}%`, top: 6 }}>
          <div style={{ fontWeight: 600, marginBottom: 3 }}>{formatX(hx, true)}</div>
          {hover.map(({ s, y }) => (
            <div key={s.id}><span className="sw" style={{ background: s.color }} />{s.label}: {formatY(y)}</div>
          ))}
        </div>
      )}
    </div>
  )
}
