import { useEffect, useState } from 'react'
import { api } from '../api'
import { fmt, units, dayLabel, minutesLabel, rid } from '../format'

export default function Approvals({ refreshKey, onChanged, focusPlan }) {
  const [plans, setPlans] = useState([])
  const [transfers, setTransfers] = useState([])
  const [audit, setAudit] = useState([])
  const [selId, setSelId] = useState(focusPlan || null)
  const [detail, setDetail] = useState(null)
  const [approval, setApproval] = useState(null)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const [lastReq, setLastReq] = useState(null)

  async function load() {
    const [p, t, a, ap] = await Promise.all([api.plans(), api.transfers(), api.audit(), api.approvals()])
    setPlans(p.plans); setTransfers(t.transfers); setAudit(a.events)
    const id = selId || p.plans[0]?.planId
    if (id) {
      setSelId(id)
      const d = await api.plan(id)
      setDetail(d)
      setApproval(ap.approvals.find((x) => x.planId === id && x.revision === d.latest.revision) || null)
    }
  }
  useEffect(() => { load() }, [refreshKey, selId]) // eslint-disable-line
  useEffect(() => { if (focusPlan) setSelId(focusPlan) }, [focusPlan])

  async function act(fn, ok) {
    setBusy(true); setMsg(null)
    try { const r = await fn(); setMsg({ kind: 'ok', text: ok(r) }); onChanged?.() }
    catch (e) { setMsg({ kind: e.status === 409 ? 'warning' : 'critical', text: `${e.body?.error || 'error'}: ${e.message}` }) }
    finally { setBusy(false); load() }
  }

  const plan = detail?.latest
  const planTransfers = transfers.filter((t) => t.planId === plan?.planId)

  return (
    <div className="approvals">
      <div>
        <div className="card">
          <div className="card-title"><h2>Approval queue</h2><button className="btn sm" onClick={load}>Refresh</button></div>
          {plans.length === 0 && <div className="muted small">No plans yet. Save a draft from the Situation screen or ask the planner.</div>}
          {plans.map((p) => (
            <div key={p.planId} className={`plan-item ${p.planId === selId ? 'active' : ''}`} onClick={() => setSelId(p.planId)}>
              <div className="row spread"><b>{p.facilityName}</b><span className={`state ${p.state}`}>{p.state.replace('_', ' ')}</span></div>
              <div className="small muted">{p.planId} · rev {p.revision} · {p.scenarioId} · by {p.createdBy}</div>
              <div className="small">Transfer {units(p.proposedUnits)}{p.requisitionUnits ? ` · requisition ${units(p.requisitionUnits)}` : ''}</div>
            </div>
          ))}
        </div>
        <div className="card">
          <div className="card-title"><h2>Audit trail</h2><span className="small muted">newest first</span></div>
          <div style={{ maxHeight: 420, overflowY: 'auto' }}>
            {audit.map((e) => (
              <div key={e.sk} className="audit-row">
                <div className="row spread"><b>{e.type.replaceAll('_', ' ').toLowerCase()}</b><span className="muted">{new Date(e.time).toLocaleTimeString('en-IN')}</span></div>
                <div className="muted">{e.actor} · {Object.entries(e.detail || {}).filter(([, v]) => typeof v !== 'object' || Array.isArray(v)).slice(0, 4).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.map((x) => typeof x === 'object' ? Object.values(x).join('/') : x).join(', ') : v}`).join(' · ')}</div>
                <div>{(e.services || []).map((s) => <span key={s} className="svc">{s}</span>)}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div>
        {!plan ? <div className="card empty">Select a plan.</div> : (
          <div className="card">
            <div className="card-title">
              <div><h2 style={{ fontSize: 18 }}>{plan.facilityName} · {plan.productLabel}</h2>
                <div className="small muted">{plan.planId} · revision {plan.revision} of {detail.revisions.length} · {plan.scenarioName}</div></div>
              <span className={`state ${plan.state}`}>{plan.state.replace('_', ' ')}</span>
            </div>

            <div className="two">
              <dl className="kv">
                <dt>Need before transfers</dt><dd>{units(plan.needUnits)} <span className="muted small">(unmet demand {fmt(plan.demandGapUnits)})</span></dd>
                <dt>After transfers</dt><dd>end with {units(plan.projectedEndUnits)} · unmet {fmt(plan.unmetDemandUnits)} · reserve gap <b>{fmt(plan.reserveGapUnits)}</b></dd>
                <dt>Snapshot / hash</dt><dd><code>{plan.snapshotId}</code> · <code>{plan.planHash}</code></dd>
                <dt>Drafted</dt><dd>{plan.createdBy} via {plan.createdVia} · {new Date(plan.createdAt).toLocaleString('en-IN')}</dd>
                {approval && <><dt>Approval</dt><dd><code>{approval.approvalId}</code> · submitted by {approval.submittedBy}{approval.decidedBy && <> · {approval.decision}d by {approval.decidedBy}</>}</dd></>}
                {approval?.executionArn && <><dt>Workflow</dt><dd className="small mono" style={{ wordBreak: 'break-all' }}>{approval.executionArn.split(':').slice(-2).join(':')}</dd></>}
              </dl>
              <div>
                <h3 style={{ marginBottom: 6 }}>Assumptions</h3>
                <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>{plan.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
              </div>
            </div>

            <h3 style={{ margin: '14px 0 6px' }}>Proposed transfers</h3>
            <table>
              <thead><tr><th>From</th><th>Lot</th><th>Expiry</th><th className="num">Units</th><th className="num">Travel</th><th className="num">Lot version</th></tr></thead>
              <tbody>
                {plan.proposed.length === 0 && <tr><td colSpan="6" className="muted">No transfers.</td></tr>}
                {plan.proposed.map((l) => (
                  <tr key={l.from + l.lot}><td>{l.fromName || l.from}</td><td>{l.lot}</td><td>{l.expiry}</td><td className="num"><b>{fmt(l.units)}</b></td><td className="num">{minutesLabel(l.travelMinutes)}</td><td className="num">v{l.lotVersion}</td></tr>
                ))}
              </tbody>
            </table>
            {plan.excluded?.length > 0 && <div className="small muted" style={{ marginTop: 6 }}>
              Excluded: {plan.excluded.map((e) => `${e.from} (${e.reason}${e.detail ? `: ${e.detail}` : ''})`).join(', ')}</div>}
            {plan.requisition && (
              <div className="alert warning banner"><span className="icon">!</span><div>
                Requisition for <b>{units(plan.requisition.units)}</b> to {plan.requisition.supplierName} ·
                earliest arrival {plan.requisition.earliestArrivalDays ? dayLabel(plan.requisition.earliestArrivalDays) : 'blocked'}
                {plan.requisition.afterReserveDeadline && <> · <b>after the reserve deadline</b></>} · state <code>{plan.requisition.state}</code>
                <div className="small muted">{plan.requisition.note}</div></div></div>
            )}

            <h3 style={{ margin: '14px 0 6px' }}>Evidence</h3>
            <div className="evidence">{plan.evidence.map((e) => <code key={e}>{e}</code>)}</div>

            <div className="row wrap" style={{ marginTop: 16 }}>
              {plan.state === 'DRAFT' && (
                <button className="btn primary" disabled={busy} onClick={() => act(() => api.submit(plan.planId, plan.revision, plan.planHash),
                  (r) => `Submitted for review. Approval ${r.approvalId} is waiting in Step Functions.`)}>Submit for review</button>
              )}
              {plan.state === 'IN_REVIEW' && approval && (<>
                <button className="btn primary" disabled={busy} onClick={() => {
                  const req = rid(); setLastReq({ id: req, approvalId: approval.approvalId })
                  act(() => api.decide(approval.approvalId, 'approve', req, 'Snowstorm cover'),
                    (r) => r.approval.state === 'RESERVED' ? `Approved. Reserved ${r.transfers.map((t) => `${fmt(t.units)} units from ${t.from} (${t.transferId})`).join(', ')}.`
                      : `Decision recorded; workflow result: ${r.approval.state}${r.approval.conflict ? ` — ${r.approval.conflict.message}` : ''}`)
                }}>{busy ? <span className="spinner" /> : 'Approve & reserve'}</button>
                <button className="btn danger" disabled={busy} onClick={() => act(() => api.decide(approval.approvalId, 'reject', rid(), 'Not needed'), () => 'Rejected.')}>Reject</button>
              </>)}
              {lastReq && lastReq.approvalId === approval?.approvalId && approval?.state !== 'IN_REVIEW' && (
                <button className="btn" disabled={busy} onClick={() => act(() => api.decide(lastReq.approvalId, 'approve', lastReq.id),
                  (r) => `Replayed request ${lastReq.id}: ${r.replayed ? 'returned the original result' : 'processed'} — transfers ${r.approval.transferIds?.join(', ') || 'none'}. No new reservation.`)}>
                  Replay same request</button>
              )}
              {(plan.state === 'CONFLICT' || plan.state === 'SUPERSEDED') && <span className="small muted">Recalculate from the Situation screen to create a fresh draft.</span>}
            </div>
            {msg && <div className={`alert ${msg.kind} banner`}><span className="icon">{msg.kind === 'ok' ? '✓' : '!'}</span><div>{msg.text}</div></div>}
            {approval?.conflict && <div className="alert critical banner"><span className="icon">✕</span><div>{approval.conflict.message} Line: {approval.conflict.line?.from} {approval.conflict.line?.lot}.</div></div>}

            {planTransfers.length > 0 && (<>
              <h3 style={{ margin: '16px 0 6px' }}>Transfers</h3>
              <table>
                <thead><tr><th>Transfer</th><th>Route</th><th className="num">Units</th><th>State</th><th></th></tr></thead>
                <tbody>{planTransfers.map((t) => (
                  <tr key={t.transferId}>
                    <td><code>{t.transferId}</code><div className="small muted">req {t.requestId}</div></td>
                    <td>{t.fromName} → {t.toName}<div className="small muted">lot {t.lot}</div></td>
                    <td className="num">{fmt(t.units)}{t.inTransitUnits ? <div className="small muted">{fmt(t.inTransitUnits)} in transit</div> : null}</td>
                    <td><span className={`state ${t.state}`}>{t.state}</span>{t.discrepancyUnits ? <div className="small">discrepancy {t.discrepancyUnits}</div> : null}</td>
                    <td>
                      {t.state === 'RESERVED' && <button className="btn sm" disabled={busy} onClick={() => act(() => api.dispatch(t.transferId), () => 'Dispatched: stock moved to in-transit; recipient not credited yet.')}>Confirm dispatch</button>}
                      {t.state === 'DISPATCHED' && <button className="btn sm" disabled={busy} onClick={() => act(() => api.receive(t.transferId), () => 'Received and credited once.')}>Confirm receipt</button>}
                    </td>
                  </tr>))}
                </tbody>
              </table>
            </>)}
          </div>
        )}
      </div>
    </div>
  )
}
