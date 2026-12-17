import { useEffect, useRef, useState } from 'react'
import { api, getOfficer, setOfficer } from './api'
import ScenarioBar from './components/ScenarioBar'
import DistrictMap from './components/DistrictMap'
import FacilityPanel from './components/FacilityPanel'
import Planner from './components/Planner'
import Approvals from './components/Approvals'
import ColdChain from './components/ColdChain'
import Lineage from './components/Lineage'

const TABS = [['situation', 'Situation'], ['planner', 'Planner'], ['approvals', 'Approvals'], ['cold', 'Cold chain'], ['lineage', 'Data lineage']]

export default function App() {
  const params = new URLSearchParams(location.search)
  const [tab, setTab] = useState(params.get('tab') || 'situation')
  const [reference, setReference] = useState(null)
  const [health, setHealth] = useState(null)
  const [error, setError] = useState(null)
  const [scenario, setScenario] = useState(null)
  const [facility, setFacility] = useState('ANT-A')
  const [product, setProduct] = useState('AMX500')
  const [overview, setOverview] = useState(null)
  const [evaluation, setEvaluation] = useState(null)
  const [transfers, setTransfers] = useState([])
  const [inReview, setInReview] = useState(0)
  const [busy, setBusy] = useState(false)
  const [pendingAsk, setPendingAsk] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [focusPlan, setFocusPlan] = useState(null)
  const [officer, setOfficerState] = useState(getOfficer())
  const seq = useRef(0)

  useEffect(() => {
    Promise.all([api.reference(), api.health()]).then(([r, h]) => {
      setReference(r); setHealth(h)
      setScenario({ ...(r.presets[params.get('preset')] || r.presets.baseline) })
    }).catch((e) => setError(e.message))
  }, [])

  useEffect(() => {
    if (!scenario) return
    const my = ++seq.current
    const t = setTimeout(async () => {
      try {
        const [ov, ev, tr, pl] = await Promise.all([
          api.overview(scenario, product), api.evaluate(scenario, facility, product), api.transfers(), api.plans()])
        if (my !== seq.current) return
        setOverview(ov); setEvaluation(ev); setTransfers(tr.transfers)
        setInReview(pl.plans.filter((p) => p.state === 'IN_REVIEW' || p.state === 'DRAFT').length)
        setError(null)
      } catch (e) { setError(e.message) }
    }, 120)
    return () => clearTimeout(t)
  }, [scenario, facility, product, refreshKey])

  if (error && !reference) return (
    <div className="card" style={{ margin: 40 }}>
      <h2>Cannot reach the Continuum API</h2>
      <p className="muted">{error}. Start it with <code>python backend/dev_server.py</code> or check <code>config.json</code>.</p>
    </div>)
  if (!reference || !scenario) return <div className="empty"><span className="spinner" /> Loading Continuum…</div>

  const changed = () => setRefreshKey((k) => k + 1)
  async function draft() {
    setBusy(true)
    try {
      const p = await api.createPlan(scenario, facility, product)
      setFocusPlan(p.planId); changed(); setTab('approvals')
    } catch (e) { alert(`${e.body?.error || 'Error'}: ${e.message}`) } finally { setBusy(false) }
  }

  return (
    <>
      <header className="topbar">
        <div className="brand"><h1>Continuum</h1><span className="tag">Winter medical supply planning</span></div>
        <span className="synthetic">Synthetic data</span>
        <nav className="tabs">
          {TABS.map(([id, label]) => (
            <button key={id} className={`tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>
              {label}{id === 'approvals' && inReview > 0 && <span className="count">{inReview}</span>}
            </button>
          ))}
        </nav>
        <div className="grow" />
        <span className="small muted" title="Where the API is running">
          {health ? `${health.store === 'dynamodb' ? 'AWS · DynamoDB' : 'Local store'} · ${health.workflow === 'stepfunctions' ? 'Step Functions' : 'local workflow'}` : ''}
        </span>
        <select value={officer} onChange={(e) => { setOfficer(e.target.value); setOfficerState(e.target.value); changed() }} aria-label="Signed-in officer">
          {reference.officers.map((o) => <option key={o.officerId} value={o.officerId}>{o.name}</option>)}
        </select>
        <button className="btn sm" onClick={async () => { if (confirm('Reload the synthetic network and clear plans?')) { await api.reset(); setFocusPlan(null); changed() } }}>Reset demo</button>
      </header>
      <main>
        {error && <div className="alert critical" style={{ marginBottom: 12 }}><span className="icon">!</span><div>{error}</div></div>}
        {tab === 'situation' && (<>
          <ScenarioBar reference={reference} scenario={scenario} setScenario={setScenario}
            facility={facility} product={product} evaluation={evaluation} />
          <div className="situation">
            <DistrictMap reference={reference} overview={overview} scenario={scenario} selected={facility}
              onSelect={setFacility} transfers={transfers} />
            <FacilityPanel evaluation={evaluation} products={reference.products} product={product} setProduct={setProduct}
              onDraft={draft} busy={busy} onAsk={(q) => { setPendingAsk(q); setTab('planner') }} />
          </div>
        </>)}
        {tab === 'planner' && <Planner scenario={scenario} facility={facility} product={product}
          pending={pendingAsk} clearPending={() => setPendingAsk(null)} onDraftSaved={changed} />}
        {tab === 'approvals' && <Approvals refreshKey={refreshKey} onChanged={changed} focusPlan={focusPlan} />}
        {tab === 'cold' && <ColdChain />}
        {tab === 'lineage' && <Lineage />}
      </main>
    </>
  )
}
