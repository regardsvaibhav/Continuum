import { useEffect, useState } from 'react'
import { api } from '../api'
import LineChart from './LineChart'
import { fmt } from '../format'

export default function ColdChain() {
  const [d, setD] = useState(null)
  useEffect(() => { api.thermal().then(setD) }, [])
  if (!d) return <div className="card empty"><span className="spinner" /></div>
  const s = d.shipment
  const W = d.options.wait, V = d.options.divert
  const pts = (o) => o.trajectory.map((p) => ({ x: p.h, y: p.tempC }))
  const markers = []
  if (W.firstExcursionHours !== null) markers.push({ x: W.firstExcursionHours, y: s.limits.minC, color: 'var(--critical)', label: `below ${s.limits.minC} °C at ${fmt(W.firstExcursionHours, 1)} h` })
  return (
    <div className="two" style={{ gridTemplateColumns: '8fr 4fr' }}>
      <div className="card">
        <div className="card-title">
          <div><h2 style={{ fontSize: 18 }}>Shipment twin · {s.shipmentId}</h2>
            <div className="small muted">{s.packaging} · {s.refrigeration} · device {s.deviceId}</div></div>
          <span className="state IN_REVIEW">{d.label}</span>
        </div>
        <div className="alert critical" style={{ marginBottom: 12 }}><span className="icon">!</span><div>
          <b>Held near Banihal for 8 hours. Night air of {Math.min(...s.ambientHourly)} °C could push the payload below {s.limits.minC} °C
          after {fmt(W.firstExcursionHours, 1)} h</b> — freezing damages insulin and vaccines.
          Diverting to the authorised Ramban cold store arrives at {fmt(V.endTempC, 1)} °C, inside limits.
        </div></div>
        <LineChart height={260} xMax={8} yMin={-2} yMax={10}
          series={[
            { id: 'wait', label: W.label, short: 'Wait', color: 'var(--series-2)', points: pts(W) },
            { id: 'div', label: V.label, short: 'Divert', color: 'var(--series-1)', points: pts(V) },
          ]}
          band={{ y0: s.limits.minC, y1: s.limits.maxC }}
          refLines={[{ y: s.limits.minC, label: `Lower limit ${s.limits.minC} °C` }, { y: s.limits.maxC, label: `Upper limit ${s.limits.maxC} °C` }]}
          markers={markers}
          formatX={(x, long) => long ? `${fmt(x, 2)} h from last reading` : `${fmt(x, 0)} h`}
          formatY={(y) => `${fmt(y, 1)} °C`} xTitle="Hours from last sensor reading" yTitle="Payload temperature"
          tableCaption="Simulated payload temperature for SH-07 under each option" />
        <div className="small muted" style={{ marginTop: 8 }}>
          Model: T(next) = A + (T(now) − A) × exp(−Δt / τ), τ = {s.tauHours} h, 15-minute steps, ambient from the route forecast. {d.note}
        </div>
      </div>
      <div className="card">
        <h3 style={{ marginBottom: 8 }}>Shipment state</h3>
        <dl className="kv" style={{ gridTemplateColumns: '120px 1fr' }}>
          <dt>Last reading</dt><dd><b>{s.lastReading.tempC} °C</b> at {new Date(s.lastReading.time).toLocaleTimeString('en-IN', { timeStyle: 'short' })} IST</dd>
          <dt>Position</dt><dd>{s.position.label}</dd>
          <dt>Limits</dt><dd>{s.limits.minC}–{s.limits.maxC} °C</dd>
          <dt>Cargo</dt><dd>{s.products.join(', ')}</dd>
          <dt>Cargo value</dt><dd>₹{fmt(s.cargoValueInr)}</dd>
        </dl>
        <h3 style={{ margin: '14px 0 6px' }}>Options</h3>
        <table><tbody>
          {[W, V].map((o) => (
            <tr key={o.label}><td>{o.label}</td><td className="num">{fmt(o.endTempC, 1)} °C</td>
              <td>{o.withinLimits ? <span style={{ color: 'var(--good-text)' }}>✓ within limits</span> : <span style={{ color: 'var(--critical)' }}>✕ excursion at {fmt(o.firstExcursionHours, 1)} h</span>}</td></tr>
          ))}
        </tbody></table>
        <div className="alert info banner"><span className="icon">i</span><div className="small">Missing readings trigger review. Any excursion holds the batch until a quality reviewer records a disposition.</div></div>
      </div>
    </div>
  )
}
