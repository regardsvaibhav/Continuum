import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import Markdown from './Markdown'
import DataView from './DataView'

const SUGGESTIONS = [
  'If snow extends delivery time to seven days, can we cover Hospital A without a new order?',
  'Which sources were excluded for Hospital A and why?',
  'What happens to Hospital A if the Lidder road to Hospital C closes?',
  'Which facilities depend on the Banihal segment?',
  'Save the current proposal as a draft for my review.',
  'Approve the transfer from Hospital B now.',
]

export default function Planner({ scenario, facility, product, pending, clearPending, onDraftSaved }) {
  const [msgs, setMsgs] = useState([])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [sel, setSel] = useState(null)
  const end = useRef(null)

  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs, busy])
  useEffect(() => {
    if (pending) { send(pending); clearPending() }
  }, [pending]) // eslint-disable-line

  async function send(text) {
    const question = (text ?? q).trim()
    if (!question || busy) return
    setQ('')
    const history = msgs.map((m) => ({ role: m.role, text: m.text }))
    setMsgs((m) => [...m, { role: 'user', text: question }])
    setBusy(true)
    try {
      const r = await api.ask(question, scenario, facility, product, history)
      setMsgs((m) => [...m, { role: 'assistant', text: r.answer, r }])
      setSel(r)
      if (r.trace?.some((t) => t.tool === 'save_draft_plan' && t.ok)) onDraftSaved?.()
    } catch (e) {
      setMsgs((m) => [...m, { role: 'assistant', text: `The planner request failed: ${e.message}`, error: true }])
    } finally { setBusy(false) }
  }

  return (
    <div className="planner">
      <div className="card chat">
        <div className="card-title"><h2>Planning assistant</h2>
          <span className="small muted">Planning agent · drafts only, never approves</span></div>
        <div className="msgs">
          {msgs.length === 0 && (
            <div className="muted small">Ask about the facility and scenario on screen. Every figure is
              recomputed by the same functions the dashboard uses and checked against tool output.</div>
          )}
          {msgs.map((m, i) => (
            <div key={i} className={`msg ${m.role}`} onClick={() => m.r && setSel(m.r)} style={{ cursor: m.r ? 'pointer' : 'default' }}>
              {m.role === 'assistant' && !m.error ? <Markdown>{m.text}</Markdown> : m.text}
              {m.r && (
                <div className="meta">
                  {m.r.fallback ? <span className="state CONFLICT">MODEL UNAVAILABLE · deterministic answer</span>
                    : <span className="svc">{m.r.model}</span>}
                  {' '}{m.r.toolCalls} tool call(s) · {(m.r.elapsedMs / 1000).toFixed(1)} s ·{' '}
                  {m.r.verification.unverified.length === 0
                    ? <span style={{ color: 'var(--good-text)' }}>✓ {m.r.verification.checked} figures match tool output</span>
                    : <span style={{ color: 'var(--critical)' }}>✕ unverified figures: {m.r.verification.unverified.join(', ')}</span>}
                </div>
              )}
            </div>
          ))}
          {busy && <div className="msg assistant"><span className="spinner" /> Calling tools…</div>}
          <div ref={end} />
        </div>
        <div className="suggestions">
          {SUGGESTIONS.map((s) => <button key={s} className="chip" onClick={() => send(s)} disabled={busy}>{s}</button>)}
        </div>
        <div className="composer">
          <textarea value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask the planner…"
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }} />
          <button className="btn primary" onClick={() => send()} disabled={busy}>Ask</button>
        </div>
      </div>
      <div className="card trace-card">
        <div className="card-title"><h2>Tool trace</h2><span className="small muted">max 10 calls per turn</span></div>
        {!sel && <div className="muted small">Select an answer to see the tools it called, their inputs and outputs.</div>}
        {sel?.trace?.map((t, i) => (
          <details key={i} className={`trace-step ${t.ok ? '' : 'fail'}`} open={i === sel.trace.length - 1}>
            <summary><b>{t.tool}</b> <span className="muted">{t.ms} ms{t.ok ? '' : ` · ${t.error}`}</span></summary>
            <TraceBody t={t} />
          </details>
        ))}
        {sel?.fallback && <div className="alert warning"><span className="icon">!</span><div>Model call failed: {sel.fallback.reason}. The deterministic comparison is shown instead.</div></div>}
      </div>
    </div>
  )
}

function TraceBody({ t }) {
  const [raw, setRaw] = useState(false)
  const output = t.ok ? t.output : { error: t.error, message: t.message }
  return (
    <div className="trace-body">
      <button className="btn sm raw-toggle" onClick={() => setRaw(!raw)}>{raw ? 'Readable view' : 'Raw JSON'}</button>
      {[['Input', t.input], [t.ok ? 'Output' : 'Error', output]].map(([name, v]) => (
        <section key={name}>
          <h3>{name}</h3>
          {raw ? <pre>{JSON.stringify(v, null, 2)}</pre> : <DataView value={v} />}
        </section>
      ))}
    </div>
  )
}
