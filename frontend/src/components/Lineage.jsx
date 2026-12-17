import { useEffect, useState } from 'react'
import { api } from '../api'
import { fmt } from '../format'

export default function Lineage() {
  const [d, setD] = useState(null)
  useEffect(() => { api.lineage().then(setD) }, [])
  if (!d) return <div className="card empty"><span className="spinner" /></div>
  const b = d.lineage.find((l) => l.eventId === 'E-1001')
  const converted = d.lineage.filter((l) => l.unitsPerPack !== 1)
  return (
    <div>
      <div className="card">
        <div className="card-title"><h2 style={{ fontSize: 18 }}>How a carton count became a usable stock figure</h2>
          <span className="small muted">{d.lineage.length} events accepted · {d.duplicates.length} duplicate · {d.quarantine.length} quarantined</span></div>
        {b && (
          <div className="row wrap" style={{ gap: 8, alignItems: 'stretch' }}>
            {[
              ['Raw report', `${b.facilityId} reports ${fmt(b.packs)} × ${b.localCode}`, `event ${b.eventId} · ${new Date(b.reportedAt).toLocaleString('en-IN')}`],
              ['Standardise', `${b.localCode} = ${b.productId}, ${b.packName}`, 'approved catalogue mapping'],
              ['Refined quantity', `${fmt(b.packs)} × ${b.unitsPerPack} = ${fmt(b.units)} units`, b.transformVersion],
              ['Allocatable', `${fmt(b.units)} − ${fmt(b.committedUnits)} committed − 600 own use − 400 reserve = 1,200`, 'snowstorm horizon: 7 days'],
            ].map(([t, v, s], i) => (
              <div key={t} className="kpi grow" style={{ minWidth: 200 }}>
                <div className="l">{i + 1}. {t}</div><div style={{ fontWeight: 600, margin: '4px 0' }}>{v}</div><div className="s">{s}</div>
              </div>
            ))}
          </div>
        )}
      </div>
      <div className="two" style={{ marginTop: 14 }}>
        <div className="card">
          <h3 style={{ marginBottom: 8 }}>Validation exceptions</h3>
          <table>
            <thead><tr><th>Event</th><th>Facility</th><th>Problem</th><th>Outcome</th></tr></thead>
            <tbody>
              {d.duplicates.map((x) => <tr key={'d' + x.eventId}><td><code>{x.eventId}</code></td><td>{x.facilityId}</td><td>Repeated event ID</td><td>Ignored — did not add another {fmt(x.ignoredUnits)} units</td></tr>)}
              {d.quarantine.map((x) => <tr key={'q' + x.eventId}><td><code>{x.eventId}</code></td><td>{x.facilityId}</td><td>{x.reasons.join(', ')} ({x.packs} × {x.localCode})</td><td>Quarantined · owner {x.owner} · {x.state}</td></tr>)}
            </tbody>
          </table>
          <div className="small muted" style={{ marginTop: 8 }}>A reviewer links the approved catalogue entry and replays the original event; the event ID makes replay idempotent.</div>
        </div>
        <div className="card">
          <h3 style={{ marginBottom: 8 }}>Pack conversions applied</h3>
          <table>
            <thead><tr><th>Event</th><th>Facility</th><th>Local</th><th className="num">Packs</th><th className="num">Units</th></tr></thead>
            <tbody>{converted.map((l) => <tr key={l.eventId}><td><code>{l.eventId}</code></td><td>{l.facilityId}</td><td>{l.localCode} ({l.packName})</td><td className="num">{fmt(l.packs)}</td><td className="num">{fmt(l.units)}</td></tr>)}</tbody>
          </table>
          <div className="small muted" style={{ marginTop: 8 }}>Raw reports and 12 months of issue history are kept in the S3 evidence bucket; every published quantity traces to an event ID and transform version.</div>
        </div>
      </div>
    </div>
  )
}
