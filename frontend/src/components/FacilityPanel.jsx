import { useState } from 'react'
import LineChart from './LineChart'
import { STATUS, REASONS, fmt, units, dayLabel, hoursLabel, minutesLabel } from '../format'

const toPts = (series) => (series || []).map((p) => ({ x: p.t, y: p.units }))

function statusOf(p) {
  if (p.demandGap > 0) return 'critical'
  if (p.reserveGap > 0) return 'warning'
  return 'ok'
}

export default function FacilityPanel({ evaluation, products, product, setProduct, onDraft, onAsk, busy }) {
  const [showCalc, setShowCalc] = useState(false)
  if (!evaluation) return <div className="card empty"><span className="spinner" /> Loading facility…</div>
  const { facility, plan, baseline, position } = evaluation
  const before = plan.before
  const after = plan.after
  const st = statusOf(before)
  const S = STATUS[st]
  const hasPlan = plan.proposed.length > 0
  const horizon = Math.max(before.horizonDays, baseline.horizonDays)

  const series = [
    { id: 'base', label: 'Usual conditions', short: 'Usual', color: 'var(--series-1)', points: toPts(baseline.series) },
    { id: 'scen', label: plan.scenarioId === 'baseline' ? 'Current scenario' : 'Winter scenario', short: 'Scenario', color: 'var(--series-2)', points: toPts(before.series) },
  ]
  if (hasPlan) series.push({ id: 'after', label: 'With proposed transfers', short: 'With transfers', color: 'var(--series-3)', points: toPts(after.series) })

  const vLines = []
  if (baseline.deliveryDays !== null) vLines.push({ x: baseline.deliveryDays, label: `usual delivery ${dayLabel(baseline.deliveryDays)}`, row: 0 })
  if (before.deliveryDays !== null && before.deliveryDays !== baseline.deliveryDays)
    vLines.push({ x: before.deliveryDays, label: `scenario delivery ${dayLabel(before.deliveryDays)}`, color: '#f47230', row: 1 })
  const markers = []
  if (before.firstShortfallDays !== null && before.firstShortfallDays < horizon)
    markers.push({ x: before.firstShortfallDays, y: 0, color: 'var(--critical)', label: `runs out ${dayLabel(before.firstShortfallDays)}`, anchor: 'end' })
  if (before.firstBelowReserveDays && before.firstBelowReserveDays > 0)
    markers.push({ x: before.firstBelowReserveDays, y: before.reserve, color: '#f18a59', label: `reserve reached ${dayLabel(before.firstBelowReserveDays)}`, anchor: 'end' })

  const headline = before.noDeliveryInHorizon
    ? `No delivery can arrive within ${before.horizonDays} days on the current routes.`
    : st === 'critical'
      ? `At ${fmt(before.dailyUse)} units a day, ${facility.name.split(' · ')[0]} runs out ${hoursLabel(before.hoursShortBeforeDelivery)} before the ${dayLabel(before.deliveryDays)} delivery.`
      : st === 'warning'
        ? `Demand is covered, but stock falls below the ${fmt(before.reserve)}-unit reserve on ${dayLabel(before.firstBelowReserveDays)}.`
        : `The ${dayLabel(before.deliveryDays)} delivery arrives with ${units(before.projectedEndUnits)} still on the shelf.`

  return (
    <div>
      <div className="card">
        <div className="card-title">
          <div>
            <h2 style={{ fontSize: 18 }}>{facility.name}</h2>
            <div className="small muted">{facility.facilityId} · {facility.districtName} district · snapshot {position.snapshotId} · {plan.scenarioName}</div>
          </div>
          <div className="row">
            <select value={product} onChange={(e) => setProduct(e.target.value)} aria-label="Product">
              {products.map((p) => <option key={p.productId} value={p.productId}>{p.label}</option>)}
            </select>
            <span className="status-pill"><span className="dot" style={{ background: S.color }} />{S.icon} {S.label}</span>
          </div>
        </div>

        <div className={`alert ${st}`} style={{ marginBottom: 12 }}>
          <span className="icon">{S.icon}</span>
          <div>
            <b>{headline}</b>
            {before.reserveGap > 0 && <div className="small">
              {before.demandGap > 0 && <>{units(before.demandGap)} would go unmet. </>}
              It needs <b>{units(before.reserveGap)}</b> now to keep the full reserve until delivery.
              {hasPlan && <> Proposed: {plan.proposed.map((l) => `${fmt(l.units)} from ${(l.fromName || l.from).split(' · ')[0]}`).join(' + ')}
                {plan.reserveGapUnits > 0 ? <> — leaves a <b>{units(plan.reserveGapUnits)}</b> reserve gap.</> : <> — closes the gap.</>}</>}
            </div>}
          </div>
        </div>

        <div className="kpis">
          <div className="kpi"><div className="l">Usable now</div><div className="v tabular">{fmt(before.usable)}</div><div className="s">{position.lots.length} lot(s), reserve {fmt(before.reserve)}</div></div>
          <div className="kpi"><div className="l">Daily use</div><div className="v tabular">{fmt(before.dailyUse)}</div><div className="s">{plan.forecast.overridden ? 'scenario override' : 'seven-day average'} · usual {fmt(baseline.dailyUse)}</div></div>
          <div className="kpi"><div className="l">Stock coverage</div><div className="v tabular">{fmt(before.coverDays, 2)} days</div><div className="s">usual {fmt(baseline.coverDays, 2)} days</div></div>
          <div className={`kpi ${before.noDeliveryInHorizon || before.deliveryDays > baseline.deliveryDays ? 'bad' : ''}`}><div className="l">Next delivery</div>
            <div className="v tabular">{before.noDeliveryInHorizon ? 'Blocked' : dayLabel(before.deliveryDays)}</div>
            <div className="s">{plan.delivery?.shipmentId} · usual {dayLabel(baseline.deliveryDays)}</div></div>
        </div>
      </div>

      <div className="card">
        <div className="card-title"><h3>Stock projection · {evaluation.product.label}</h3>
          <button className="btn sm" onClick={() => setShowCalc(!showCalc)}>{showCalc ? 'Hide' : 'Show'} calculation</button></div>
        <LineChart series={series} xMax={horizon} yMin={0}
          refLines={[{ y: before.reserve, label: `Reserve ${fmt(before.reserve)}` }]}
          vLines={vLines} markers={markers}
          formatX={(x, long) => long ? `${dayLabel(+x.toFixed(2))} (${fmt(x * 24, 0)} h)` : `d${fmt(x, 1)}`}
          formatY={(y) => fmt(y)} xTitle="Days from start of today" yTitle="Usable units"
          tableCaption={`Projected usable units of ${evaluation.product.label} at ${facility.name}`} />
        {showCalc && (
          <table style={{ marginTop: 10 }}>
            <thead><tr><th>Planning input or result</th><th className="num">Usual conditions</th><th className="num">{plan.scenarioName}</th></tr></thead>
            <tbody>
              <tr><td>Daily consumption</td><td className="num">{units(baseline.dailyUse)}</td><td className="num">{units(before.dailyUse)}</td></tr>
              <tr><td>Time to next delivery</td><td className="num">{fmt(baseline.deliveryDays)} days</td><td className="num">{before.noDeliveryInHorizon ? 'blocked' : `${fmt(before.deliveryDays)} days`}</td></tr>
              <tr><td>Demand before delivery</td><td className="num">{units(baseline.demandBeforeDelivery)}</td><td className="num">{units(before.demandBeforeDelivery)}</td></tr>
              <tr><td>Stock coverage</td><td className="num">{fmt(baseline.coverDays, 2)} days</td><td className="num">{fmt(before.coverDays, 2)} days</td></tr>
              <tr><td>Demand plus reserve</td><td className="num">{units(baseline.demandPlusReserve)}</td><td className="num">{units(before.demandPlusReserve)}</td></tr>
              <tr><td>Gap against that target</td><td className="num">{units(baseline.reserveGap)}</td><td className="num"><b>{units(before.reserveGap)}</b></td></tr>
            </tbody>
          </table>
        )}
      </div>

      <div className="card">
        <div className="card-title">
          <h3>Nearby stock · authorised sources</h3>
          <span className="small muted">{plan.notAuthorisedCount} facilities outside {facility.districtName} not authorised</span>
        </div>
        <table>
          <thead><tr><th>Source</th><th className="num">On hand</th><th className="num">Keeps for own use + reserve</th><th className="num">Surplus</th><th className="num">Travel</th><th>Proposed action</th></tr></thead>
          <tbody>
            {plan.candidates.map((c) => {
              const take = plan.proposed.filter((l) => l.from === c.from).reduce((a, l) => a + l.units, 0)
              return (
                <tr key={c.from} className={take ? 'proposed' : ''}>
                  <td><b>{c.fromName}</b><div className="small muted">{c.lots.map((l) => `${l.lotId} exp ${l.expiry}`).join(', ')}</div></td>
                  <td className="num">{fmt(c.onHand)}</td>
                  <td className="num">{fmt(c.protectedUse)} + {fmt(c.protectedReserve)}</td>
                  <td className="num">{fmt(c.surplus)}</td>
                  <td className="num">{minutesLabel(c.travelMinutes)}</td>
                  <td>{take ? <b>Transfer {units(take)}</b> : <span className="muted">Not needed</span>}</td>
                </tr>
              )
            })}
            {plan.excluded.map((e) => (
              <tr key={e.from} className="excluded">
                <td>{e.fromName}{e.lotNotes?.length > 0 && <div className="small">{e.lotNotes.map((n) => `${n.lotId}: ${REASONS[n.reason]}${n.detail ? ` (${n.detail})` : ''}`).join('; ')}</div>}</td>
                <td className="num">{fmt(e.onHand)}</td>
                <td className="num">{e.type === 'hospital' ? `${fmt(e.protectedUse)} + ${fmt(e.protectedReserve)}` : '—'}</td>
                <td className="num">{e.reason === 'scheduled_delivery' ? 'Available' : fmt(e.surplus)}</td>
                <td className="num">{e.reason === 'scheduled_delivery' ? (plan.delivery?.etaDays ? `${plan.delivery.etaDays} days` : 'blocked') : minutesLabel(e.travelMinutes)}</td>
                <td><span className={`reason ${e.reason}`}>{REASONS[e.reason] || e.reason}{e.detail ? `: ${e.detail}` : ''}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
        {plan.requisition && (
          <div className="alert warning banner">
            <span className="icon">!</span>
            <div>Redistribution leaves a <b>{units(plan.requisition.units)}</b> reserve gap{plan.requisition.demandUnits > 0 && <> and <b>{units(plan.requisition.demandUnits)}</b> of unmet demand</>}.
              A requisition to {plan.requisition.supplierName} would be drafted;
              {plan.requisition.afterReserveDeadline
                ? <> its earliest arrival ({plan.requisition.earliestArrivalDays ? dayLabel(plan.requisition.earliestArrivalDays) : 'blocked'}) is <b>after the reserve deadline</b> ({dayLabel(plan.reserveDeadlineDays)}).</>
                : <> it can arrive by {dayLabel(plan.requisition.earliestArrivalDays)}.</>}
              <div className="small muted">Simulated only. No external order is sent.</div></div>
          </div>
        )}
        <div className="row" style={{ marginTop: 12 }}>
          <button className="btn primary" disabled={busy || (!hasPlan && !plan.requisition)} onClick={onDraft}>
            {busy ? <span className="spinner" /> : 'Save as draft plan'}</button>
          <button className="btn" onClick={() => onAsk(`If snow extends delivery time, can we cover ${facility.name.split(' · ')[0]} without a new order?`)}>Ask the planner</button>
          <span className="small muted grow" style={{ textAlign: 'right' }}>Plan hash <code>{plan.planHash}</code> · {plan.evidence.length} evidence records</span>
        </div>
      </div>
    </div>
  )
}
