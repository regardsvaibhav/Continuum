import { fmt } from '../format'

const CLOSABLE = ['LIDDER', 'KOKERNAG-LINK', 'RAZDAN-PASS', 'SADHNA-PASS', 'NH44-VALLEY']

export default function ScenarioBar({ reference, scenario, setScenario, facility, product, evaluation }) {
  const presets = reference.presets
  const key = `${facility}|${product}`
  const delay = scenario.segmentDelays?.['NH44-BANIHAL'] || 0
  const override = scenario.demandOverrides?.[key]
  const fc = evaluation?.plan?.forecast
  const baseDaily = fc ? Math.round(fc.baseDailyUse) : 500
  const surv = evaluation?.surveillance || []
  const lastTwo = surv.slice(-2)
  const ariChange = lastTwo.length === 2 ? (lastTwo[1].ariCases / lastTwo[0].ariCases - 1) * 100 : null

  const activePreset = Object.entries(presets).find(([, p]) =>
    JSON.stringify(norm(p)) === JSON.stringify(norm(scenario)))?.[0]

  const update = (patch) => setScenario({ ...scenario, name: 'Custom scenario', ...patch })
  const setDelay = (d) => update({ segmentDelays: d > 0 ? { 'NH44-BANIHAL': d } : {} })
  const setDaily = (v) => {
    const o = { ...(scenario.demandOverrides || {}) }
    if (v === null || Math.round(v) === baseDaily) delete o[key]
    else o[key] = v
    update({ demandOverrides: o })
  }
  const toggle = (seg) => {
    const c = new Set(scenario.closedSegments || [])
    c.has(seg) ? c.delete(seg) : c.add(seg)
    update({ closedSegments: [...c] })
  }
  const segName = (id) => reference.segments.find((s) => s.segmentId === id)?.name || id
  const daily = override ?? baseDaily

  return (
    <div className="card">
      <div className="scenario">
        <div className="presets">
          <h3>Scenario</h3>
          {Object.entries(presets).map(([id, p]) => (
            <button key={id} className={`preset ${activePreset === id ? 'active' : ''}`}
              onClick={() => setScenario({ ...p, closedSegments: [...p.closedSegments] })}>{p.name}</button>
          ))}
          {!activePreset && <div className="small muted">Custom scenario</div>}
        </div>

        <div className="control">
          <label><span>Delivery delay on NH-44 (Banihal)</span><b className="tabular">+{delay} days</b></label>
          <input type="range" min="0" max="7" step="1" value={delay} onChange={(e) => setDelay(+e.target.value)} />
          <div className="hint">
            Scheduled delivery to {evaluation?.facility?.name || 'this facility'}: {evaluation?.plan?.delivery
              ? <>day {evaluation.plan.delivery.baseEtaDays} → <b>{evaluation.plan.delivery.etaDays ?? 'blocked'}</b></> : '—'}
          </div>
          <div className="hint">
            Source: {reference.segments[0].source} · {new Date(reference.segments[0].reportedAt).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}
          </div>
        </div>

        <div className="control">
          <label><span>Daily use at {evaluation?.facility?.name?.split(' · ')[0] || facility}</span>
            <b className="tabular">{fmt(daily)} / day</b></label>
          <input type="range" min={Math.round(baseDaily * 0.5 / 10) * 10} max={Math.round(baseDaily * 2.2 / 10) * 10} step="10"
            value={daily} onChange={(e) => setDaily(+e.target.value)} />
          <div className="hint">
            Forecast {fmt(baseDaily)}/day ({fc?.method || 'seven-day average'}; {fc ? `${fc.trendPct > 0 ? '+' : ''}${fmt(fc.trendPct)}% vs prior 4 weeks` : ''}).
            {ariChange !== null && <> District ARI reports <b>{ariChange > 0 ? '+' : ''}{fmt(ariChange)}%</b> week on week.</>}
            {override !== undefined && <> <button className="btn sm" onClick={() => setDaily(null)}>Use forecast</button></>}
          </div>
        </div>

        <div style={{ maxWidth: 330 }}>
          <h3 style={{ marginBottom: 6 }}>Road status</h3>
          <div className="chips">
            {CLOSABLE.map((s) => {
              const closed = scenario.closedSegments?.includes(s)
              return (
                <button key={s} className={`chip ${closed ? 'closed' : ''}`} title={segName(s)} onClick={() => toggle(s)}>
                  {closed ? '✕ ' : ''}{segName(s).replace(/ road.*| \(.*\)/, '')}{closed ? ' closed' : ''}
                </button>
              )
            })}
            {delay > 0 && <span className="chip delayed">NH-44 Banihal +{delay} d</span>}
          </div>
          <div className="hint small muted" style={{ marginTop: 6 }}>Scenarios never change live stock.</div>
        </div>
      </div>
    </div>
  )
}

function norm(p) {
  return {
    d: Object.fromEntries(Object.entries(p.segmentDelays || {}).filter(([, v]) => v > 0)),
    c: [...(p.closedSegments || [])].sort(),
    o: Object.fromEntries(Object.entries(p.demandOverrides || {}).map(([k, v]) => [k, +v])),
  }
}
