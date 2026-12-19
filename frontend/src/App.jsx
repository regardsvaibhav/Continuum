import { useEffect, useRef, useState } from 'react'
import { api, getOfficer, setOfficer } from './api'
import ScenarioBar from './components/ScenarioBar'
import DistrictMap from './components/DistrictMap'
import FacilityPanel from './components/FacilityPanel'
import Planner from './components/Planner'
import Approvals from './components/Approvals'
import ColdChain from './components/ColdChain'
import Lineage from './components/Lineage'
import About from './components/About'
import Landing from './components/Landing'

const NAV = [
  ['Home', [['home', 'Opening page', '○']]],
  ['Monitor', [['situation', 'Situation', '◎']]],
  ['Plan', [['planner', 'Planner', '✦'], ['approvals', 'Approvals', '☑']]],
  ['Evidence', [['cold', 'Cold chain', '❄'], ['lineage', 'Data lineage', '⇢']]],
  ['Project', [['about', 'About us', '◇']]],
]
const PAGES = {
  situation: { caption: 'Monitor / Situation', title: 'Anantnag district', note: 'Scenarios never change live stock' },
  planner: { caption: 'Plan / Planner', title: 'Planning agent', note: 'Drafts only, never approves' },
  approvals: { caption: 'Plan / Approvals', title: 'Approvals', note: 'Draft · review · reserve · dispatch · receipt' },
  cold: { caption: 'Evidence / Cold chain', title: 'Cold chain', note: 'Wait or divert a held cold box' },
  lineage: { caption: 'Evidence / Data lineage', title: 'Data lineage', note: 'From facility report to usable stock' },
  about: { caption: 'Project / About us', title: 'About us', note: 'The team behind Continuum' },
}

export default function App() {
  const params = new URLSearchParams(location.search)
  const [tab, setTabState] = useState(PAGES[params.get('tab')] ? params.get('tab') : params.get('preset') ? 'situation' : 'home')
  const setTab = (t) => {
    setTabState(t)
    const q = new URLSearchParams(location.search)
    t === 'home' ? q.delete('tab') : q.set('tab', t)
    history.replaceState(null, '', `${location.pathname}${q.toString() ? '?' + q : ''}`)
    scrollTo(0, 0)
  }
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

  if (tab === 'home') return <Landing onEnter={setTab} />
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

  const officerObj = reference.officers.find((o) => o.officerId === officer)
  const head = PAGES[tab]
  const counts = overview?.counts || { ok: 0, warning: 0, critical: 0 }
  const moving = transfers.filter((t) => t.state === 'RESERVED' || t.state === 'DISPATCHED').length
  const stores = reference.facilities.filter((f) => f.type === 'warehouse').length

  return (
    <>
      <header className="topbar">
        <div className="brand"><span className="mark" /><h1>Continuum</h1></div>
        <span className="flag warn" title="All stock, facilities and reports are generated">Synthetic data</span>
        <span className="flag plain">Snapshot {reference.meta.snapshotDate}</span>
        <div className="grow" />
        {health && <>
          <span className="flag ok" title="Where stock is stored">{health.store === 'dynamodb' ? 'DynamoDB' : 'Store local'}</span>
          <span className="flag ok" title="Approval workflow engine">{health.workflow === 'stepfunctions' ? 'Step Functions' : 'Workflow local'}</span>
        </>}
        <span className="divider" />
        <select value={officer} onChange={(e) => { setOfficer(e.target.value); setOfficerState(e.target.value); changed() }} aria-label="Signed-in officer">
          {reference.officers.map((o) => <option key={o.officerId} value={o.officerId}>{o.name}</option>)}
        </select>
        <button className="btn sm" onClick={async () => { if (confirm('Reload the synthetic network and clear plans?')) { await api.reset(); setFocusPlan(null); changed() } }}>Reset demo</button>
      </header>

      <aside className="sidebar">
        {NAV.map(([group, items]) => (
          <div key={group}>
            <div className="group micro">{group}</div>
            {items.map(([id, label, ico]) => (
              <button key={id} className={`nav ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>
                <span className="ico" aria-hidden="true">{ico}</span>{label}
                {id === 'approvals' && inReview > 0 && <span className="count">{inReview}</span>}
              </button>
            ))}
          </div>
        ))}
        <div className="foot micro">Winter medical supply<br />Kashmir valley · NH-44</div>
      </aside>

      <main>
        <div className="page-head">
          <div>
            <div className="micro">{head.caption}</div>
            <h1>{head.title}</h1>
            <div className="sub">
              <span>{officerObj?.name}</span>
              <span className="flag info">{scenario.name || 'Custom scenario'}</span>
              <span className="flag plain">{head.note}</span>
            </div>
          </div>
          {tab === 'situation' && <div className="row">
            <button className="btn" onClick={() => setTab('planner')}>Ask the planner</button>
            <button className="btn" onClick={() => setTab('approvals')}>Review plans</button>
          </div>}
        </div>

        {tab === 'situation' && (
          <div className="strip">
            <div className="crit"><div className="micro">✕ Runs out</div><div className="v">{counts.critical}</div><div className="s">hospitals short before delivery</div></div>
            <div className="warn"><div className="micro">! Reserve at risk</div><div className="v">{counts.warning}</div><div className="s">below safety stock</div></div>
            <div className="good"><div className="micro">✓ Covered</div><div className="v">{counts.ok}</div><div className="s">of {counts.ok + counts.warning + counts.critical} hospitals</div></div>
            <div><div className="micro">Stores</div><div className="v">{stores}</div><div className="s">depots and warehouses</div></div>
            <div><div className="micro">Transfers</div><div className="v">{moving}</div><div className="s">reserved or on the road</div></div>
            <div><div className="micro">Needs you</div><div className="v">{inReview}</div><div className="s">plans in draft or review</div></div>
          </div>
        )}

        <div className="content">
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
          {tab === 'about' && <About />}
        </div>
      </main>
    </>
  )
}
