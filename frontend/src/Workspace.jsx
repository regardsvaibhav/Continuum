import { useState, useEffect, useRef, lazy, Suspense } from 'react'
import { query, post, returnToLogin, signOut, start, requestId, fmt, stamp } from './client'
import { Panel, Grid, Button, Fields, Metric, Projection, Sources, History, ForecastPlot } from './Widgets'
import { Decisions, Quality, Studio, Explorer } from './Operations'

import { Navigation, ObjectBar, NetworkHeading, pageNames, pageTitle } from './ConsoleShell'
import NetworkEvents from './NetworkEvents'

const Account = lazy(() => import('./Account'))
const AgentPanel = lazy(() => import('./AgentPanel'))
const NetworkAtlas = lazy(() => import('./NetworkAtlas'))
const select = (k, def) => new URLSearchParams(location.search).get(k) || def
const initial = {
  state: select('state', '21'),
  district: select('district', '369'),
  facility: select('site', 'FAC-369-001'),
  product: select('sku', 'AMX500'),
}
const startingPage = pageNames.find((n) => n === select('view')) || 'Network'
const link = (k, v) => {
  const params = new URLSearchParams(location.search)
  params.set(k, v)
  window.history.replaceState(null, '', '?' + params)
}

export default function Workspace() {
  const [session, setSession] = useState(null),
    [access, setAccess] = useState('starting')
  const [area, setArea] = useState(initial),
    [page, setPage] = useState(startingPage)
  const [districts, setDistricts] = useState([]),
    [sites, setSites] = useState([]),
    [products, setProducts] = useState([])
  const [rows, setRows] = useState([]),
    [notices, setNotices] = useState([])
  const [a, setA] = useState(null),
    [delay, setDelay] = useState(4),
    [daily, setDaily] = useState('')
  const [closed, setClosed] = useState([]),
    [context, setContext] = useState(''),
    [run, setRun] = useState(null)
  const [selected, setSelected] = useState(null),
    [status, setStatus] = useState(null),
    [refresh, setRefresh] = useState(0)
  const [agentOpen, setAgentOpen] = useState(() => window.innerWidth >= 1050)
  const [scenarioOpen, setScenarioOpen] = useState(startingPage === 'Inventory')
  const [expanded, setExpanded] = useState(false)
  const [highlight, setHighlight] = useState(null)
  const previous = useRef('Network')
  const scrollRoot = useRef(null)
  const [busy, setBusy] = useState(false),
    [cohort, setCohort] = useState([])
  const [queued, setQueued] = useState(false),
    [registry, setRegistry] = useState(null),
    [activity, setActivity] = useState(null)
  const [corridor, setCorridor] = useState(null)
  const [runs, setRuns] = useState([]),
    [reviewed, setReviewed] = useState(''),
    [noticeId, setNoticeId] = useState(null)
  const identity = session?.person,
    counts = session?.counts
  const { state, district, facility, product } = area
  const params = {
    facilityId: facility,
    productId: product,
    delay,
    dailyUse: Number(daily),
    closed,
    ...selected,
  }
  const fail = (e) => setStatus({ error: true, text: e.message })
  const refreshData = () => {
    setStatus(null)
    setRefresh((x) => x + 1)
  }
  const navigate = (t) => {
    if (!pageNames.includes(t)) return
    if (page !== 'Planner') previous.current = page
    if (window.innerWidth < 1050 && t !== 'Planner') setAgentOpen(false)
    setPage(t)
    if (t !== 'Network') setHighlight(null)
    setExpanded(false)
    setScenarioOpen(t === 'Inventory')
    link('view', t)
    setStatus(null)
    scrollRoot.current?.scrollTo(0, 0)
  }
  const closeAgent = () => {
    if (page === 'Planner') navigate(previous.current)
    setAgentOpen(false)
  }
  const agentScenario = ({ delay: days, dailyUse, closed: segments }) => {
    if (days != null) setDelay(days)
    if (dailyUse != null) {
      setDaily(dailyUse || '')
      setSelected(null)
    }
    if (segments) setClosed(segments)
    setScenarioOpen(true)
  }
  const change = (k, v, pick = null) => {
    if (!pick && area[k] === v) return
    if (k === 'state' && state !== v) setDistricts([])
    if ((k === 'state' && (state !== v || pick?.district !== district)) || k === 'district') setSites([])
    if (k !== 'product' && !(pick?.facility === facility && pick?.district === district)) setProducts([])
    setStatus(null)
    setRuns([])
    setNoticeId(null)
    setReviewed('')
    setNotices([])
    setRows([])
    setArea((old) => ({
      ...old,
      [k]: v,
      ...(k === 'state' ? { district: '', facility: '' } : k === 'district' ? { facility: '' } : {}),
      ...pick,
    }))
    setSelected(null)
    setClosed([])
    setContext('')
    setRun(null)
    setDaily('')
    setCohort([])
    setA(null)
  }
  const chooseScenario = async (item, target) => {
    const available = item.stateCodes.filter((code) => session.states.some((s) => s.stateCode === code))
    if (!available.length) return
    if (target) {
      const d = target.split('-')[1]
      try {
        for (const sc of available) {
          const ds = await query('districts', { stateCode: sc })
          if (ds.some((x) => x.districtCode === d)) {
            if (target !== facility) change('state', sc, { district: d, facility: target })
            else navigate('Inventory')
            setExpanded(false)
            setAgentOpen(window.innerWidth >= 1050)
            return
          }
        }
      } catch (e) {
        fail(e)
        return
      }
    }
    change('state', available[0])
    setExpanded(false)
  }
  const changeLane = (seg) =>
    setClosed((old) => (old.includes(seg) ? old.filter((c) => c !== seg) : [...old, seg]))
  const focus = ({ stateCode, districtCode, facilityId }) => {
    if (!session.states.some((s) => s.stateCode === stateCode)) return
    if (districtCode && facilityId) {
      if (facilityId !== facility)
        change('state', stateCode, { district: districtCode, facility: facilityId })
    } else change('state', stateCode)
    navigate('Network')
  }
  const mutate = async (fn, success) => {
    if (busy) return
    setBusy(true)
    setStatus(null)
    try {
      await fn()
      if (success) {
        setStatus({ text: success })
        setRefresh((x) => x + 1)
      }
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => {
    const breakpoint = window.matchMedia('(min-width: 1050px)')
    const respond = () => setAgentOpen(breakpoint.matches)
    breakpoint.addEventListener('change', respond)
    return () => breakpoint.removeEventListener('change', respond)
  }, [])
  useEffect(() => {
    start()
      .then(async (ok) => {
        if (!ok) {
          setAccess('login')
          return
        }
        const r = await query('overview')
        if (startingPage === 'Cold chain' && (r.person.stateCode || r.person.districtCode))
          navigate('Network')
        setSession(r)
        setAccess('ready')
        if (!r.states.some((s) => s.stateCode === state)) change('state', r.states[0].stateCode)
      })
      .catch((e) => {
        if (e.status === 403 && e.message === 'No active workspace assignment') {
          setAccess('unassigned')
          return
        }
        fail(e)
        setAccess('failed')
      })
  }, [])
  useEffect(() => {
    if (!session) return
    let active = true
    query('districts', { stateCode: state })
      .then((x) => {
        if (!active) return
        setDistricts(x)
        if (x.length && !x.some((d) => d.districtCode === district)) change('district', x[0].districtCode)
      })
      .catch(fail)
    return () => {
      active = false
    }
  }, [session, state])
  useEffect(() => {
    if (!session || !district || !districts.some((d) => d.districtCode === district)) return
    let active = true
    query('facilities', { districtCode: district })
      .then((x) => {
        if (!active) return
        setSites(x)
        if (!x.some((s) => s.facilityId === facility)) change('facility', x[0].facilityId)
      })
      .catch(fail)
    return () => {
      active = false
    }
  }, [session, district, districts])
  useEffect(() => {
    if (!session || !facility || !sites.some((s) => s.facilityId === facility)) return
    let active = true
    const scope = { facilityId: facility, productId: product }
    Promise.all([query('products', scope), query('history', scope), query('notices', scope)])
      .then(([items, h, news]) => {
        if (!active) return
        setProducts(items)
        setRows(h)
        setNotices(news)
        link('state', state)
        link('district', district)
        link('site', facility)
        link('sku', product)
      })
      .catch(fail)
    return () => {
      active = false
    }
  }, [session, sites, facility, product])
  useEffect(() => {
    if (!session || !facility || !sites.some((s) => s.facilityId === facility)) return
    let active = true
    setQueued(true)
    setCohort([])
    const timer = setTimeout(
      () =>
        post('evaluate', params)
          .then((x) => {
            if (active) {
              setA(x)
              setQueued(false)
            }
          })
          .catch((e) => {
            if (active) {
              setQueued(false)
              setA(null)
              fail(e)
            }
          }),
      180,
    )
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [session, sites, facility, product, delay, daily, closed, selected, refresh])
  useEffect(() => {
    if (!session) return
    let live = true
    if (['Decisions', 'Governance'].includes(page))
      query('activity')
        .then((r) => {
          if (live) setActivity(r)
        })
        .catch(fail)
    if (['Ontology', 'Workshop', 'Explorer', 'Governance'].includes(page))
      query('ontology')
        .then((r) => {
          if (live) setRegistry(r)
        })
        .catch(fail)
    if (page === 'Cold chain')
      query('corridor')
        .then((r) => {
          if (live) setCorridor(r)
        })
        .catch(fail)
    return () => {
      live = false
    }
  }, [session, page, refresh])
  useEffect(() => {
    if (!session || !facility || page !== 'Forecast lab' || !sites.some((x) => x.facilityId === facility))
      return
    let live = true
    query('runs', { facilityId: facility, productId: product })
      .then((r) => {
        if (live) setRuns(r)
      })
      .catch(fail)
    return () => {
      live = false
    }
  }, [session, facility, product, sites, page, run?.id, refresh])
  useEffect(() => {
    if (run?.status !== 'queued') return
    let live = true,
      timer,
      failures = 0
    async function check() {
      try {
        const result = await query('forecast', { id: run.id })
        if (!live) return
        failures = 0
        setRun(result)
      } catch (e) {
        if (!live) return
        if (++failures >= 3) fail(new Error('Forecast status unavailable. Refresh to check the run again.'))
        else timer = setTimeout(check, 7000 * failures)
      }
    }
    timer = setTimeout(check, 7000)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [run, refresh])
  if (!session && access === 'login')
    return (
      <Suspense fallback={<div className="entry">Opening sign-in…</div>}>
        <Account />
      </Suspense>
    )
  if (!session)
    return (
      <div className="entry">
        <div className="welcome">
          <div className="wordmark">
            <i /> CONTINUUM <em>INDIA</em>
          </div>
          <h1>{access === 'unassigned' ? 'Workspace access required' : 'National supply operations'}</h1>
          <p>
            {access === 'unassigned'
              ? 'You’re signed in. Ask your workspace administrator to assign a role using your username and verified email address.'
              : 'Medical supply simulation · authorized workspace'}
          </p>
          {status && <p role="alert">{status.text}</p>}
          {access === 'starting' ? (
            <span>Connecting to workspace…</span>
          ) : access === 'unassigned' ? (
            <div className="welcomeActions">
              <Button onClick={() => location.reload()}>Check access</Button>
              <Button quiet onClick={signOut}>
                Sign out
              </Button>
            </div>
          ) : (
            <div className="welcomeActions">
              <Button onClick={() => location.reload()}>Retry</Button>
              <Button quiet onClick={returnToLogin}>
                Sign in again
              </Button>
            </div>
          )}
        </div>
      </div>
    )
  const p = a?.position
  const controls = (
    <ObjectBar {...{ area, districts, sites, products, change, busy }} states={session.states} />
  )
  const scenario = (
    <div className="scenarioLine">
      <label>
        Additional delay <b>{delay}d</b>
        <input type="range" min="0" max="21" value={delay} onChange={(e) => setDelay(+e.target.value)} />
      </label>
      <label>
        Daily use override
        <input
          type="number"
          min="0"
          max="10000000"
          placeholder={String(p?.dailyUse || 0)}
          value={daily}
          onChange={(e) => {
            setDaily(e.target.value)
            setSelected(null)
          }}
        />
      </label>
      <span>{closed.length} lane closures</span>
      <Button
        quiet
        onClick={() => {
          setClosed([])
          setDelay(0)
          setDaily('')
          setSelected(null)
        }}
      >
        Baseline
      </Button>
      <Button quiet onClick={() => navigate('Forecast lab')}>
        Forecast lab ↗
      </Button>
      <Button
        disabled={
          busy || queued || !a || identity.role !== 'planner' || !(a.proposed.length || a.requisition)
        }
        onClick={() =>
          mutate(async () => {
            await post('draft', { ...params, previewId: a.previewId, requestId: requestId() })
            navigate('Decisions')
          }, 'Draft saved for review')
        }
      >
        Save draft
      </Button>
    </div>
  )
  const sources = a && <Sources a={a} change={changeLane} />
  const contextBlock = a && (
    <Fields
      value={{
        Facility: p.name,
        Product: product,
        Lot: p.lotId,
        Expiry: p.expiry,
        'Scheduled inbound': p.shipmentId,
        'Planned units': fmt(p.deliveryUnits),
        'Committed transfers': Object.keys(p.incoming).length,
        'Awaiting procurement': fmt(p.onOrder),
        'Plan preview': a.previewId,
        'Ledger revision': p.version,
      }}
    />
  )
  const atlas = (
    <Suspense fallback={<div className="mapLoading">Loading supply network…</div>}>
      <NetworkAtlas
        {...{ districts, state, district, sites, facility, product, highlight }}
        scenarios={session.scenarios}
        states={session.states}
        choose={change}
        preview={a}
        onInspect={() => navigate('Inventory')}
      />
    </Suspense>
  )
  const widgets = {
    Projection: a && <Projection a={a} />,
    Sources: sources,
    Stock: contextBlock,
    Map: <div className="workshopMap">{atlas}</div>,
    Evidence: <History rows={rows.slice(-7)} />,
  }
  const mapPage = page === 'Network'
  const network = mapPage || page === 'Inventory'
  const agentPage = page === 'Planner'
  return (
    <div className={'ci console ' + (agentOpen ? 'withAgent ' : '') + (agentPage ? 'agentPage' : '')}>
      <Navigation
        {...{ page, session, navigate, agentOpen, sites, districts, products, change, queued }}
        refresh={refreshData}
        toggleAgent={() => (agentPage ? closeAgent() : setAgentOpen((v) => !v))}
      />
      <main className={'workArea ' + (mapPage ? 'atlasPage' : '')} ref={scrollRoot}>
        <div className={'desk ' + (mapPage && expanded ? 'eventsExpanded' : '')}>
          {network ? (
            <NetworkHeading {...{ page, navigate, counts, session, scenarioOpen, setScenarioOpen, params }} />
          ) : (
            <div className="sectionhead">
              <h1>{pageTitle(page)}</h1>
              <small>
                {[
                  session.states.find((s) => s.stateCode === state)?.name,
                  sites.find((s) => s.facilityId === facility)?.name,
                  product,
                ]
                  .filter(Boolean)
                  .join(' / ')}
              </small>
            </div>
          )}
          {status && (
            <div role="alert" className={'notice ' + (status.error ? 'error' : '')}>
              {status.text}
            </div>
          )}
          {!['Decisions', 'Cold chain', 'Governance', 'Ontology'].includes(page) && controls}
          {((network && scenarioOpen) || page === 'Allocation') && scenario}
          {queued && <div className="loadingbar" role="progressbar" aria-label="Updating scenario" />}
          {a?.derived.alerts.map((x) => (
            <div key={x.name} className="notice">
              {x.name} · {x.metric} exceeds threshold by rule · {fmt(x.value)} units
            </div>
          ))}
          {mapPage && (
            <>
              <div className="atlasCanvas">{atlas}</div>
              <NetworkEvents
                {...{
                  session,
                  a,
                  chooseScenario,
                  changeLane,
                  navigate,
                  busy,
                  expanded,
                  setExpanded,
                  highlight,
                  setHighlight,
                }}
              />
            </>
          )}
          {page === 'Inventory' && a && (
            <>
              <div className="metrics">
                <Metric
                  title="Available now"
                  value={fmt(p.available)}
                  hint={fmt(p.held) + ' held · ' + fmt(p.reserved) + ' reserved'}
                />
                <Metric
                  title="Time to receipt"
                  value={a.days + ' days'}
                  hint={p.etaDays + ' scheduled + ' + delay + ' extra'}
                />
                <Metric
                  title="Reserve gap"
                  value={fmt(a.before.reserveGap)}
                  hint={fmt(a.before.unmet) + ' units of unmet demand'}
                  tone={a.before.reserveGap ? 'risk' : ''}
                />
                <Metric
                  title="Proposed transfers"
                  value={fmt(a.proposed.reduce((n, x) => n + x.units, 0))}
                  hint={
                    a.proposed.length + (a.proposed.length === 1 ? ' source' : ' sources') + ' · proposed'
                  }
                  tone="blue"
                />
              </div>
              <div className="twocol">
                <div>{widgets.Projection}</div>
                <div>
                  <Panel title="Facility position">{contextBlock}</Panel>
                </div>
              </div>
              {sources}
            </>
          )}
          {page === 'Allocation' && a && (
            <>
              <Panel
                title="Competing facilities"
                sub="Prioritize unmet demand, then reserve shortfalls. All sites draw from one donor ledger."
                action={
                  <Button
                    disabled={busy || queued}
                    onClick={() =>
                      mutate(async () =>
                        setCohort(
                          await post('allocate', { ...params, facilities: sites.map((s) => s.facilityId) }),
                        ),
                      )
                    }
                  >
                    Compare district
                  </Button>
                }
              >
                <Grid
                  columns={['Priority', 'Facility', 'Gap', 'Proposed', 'Unmet after', 'Requisition']}
                  rows={cohort.map((r, i) => [
                    i + 1,
                    r.position.name,
                    fmt(r.before.reserveGap),
                    fmt(r.proposed.reduce((n, l) => n + l.units, 0)),
                    fmt(r.after.unmet),
                    fmt(r.requisition),
                  ])}
                  empty="Run a comparison to see the shared allocation."
                />
              </Panel>
              {sources}
              {widgets.Projection}
            </>
          )}
          {page === 'Forecast lab' && (
            <>
              <Panel
                title="Demand context"
                sub={
                  session.forecastEnabled
                    ? 'Amazon Chronos-3 · text translated by GLM 5 on Bedrock'
                    : 'Local seven-day control · steering requires the AWS worker'
                }
              >
                <div className="inputs">
                  <textarea
                    rows={3}
                    maxLength={1000}
                    aria-label="Demand hypothesis"
                    placeholder="Describe a dated demand event for this facility…"
                    value={context}
                    onChange={(e) => {
                      setContext(e.target.value)
                      setNoticeId(null)
                    }}
                  />
                  <Button
                    disabled={
                      !a ||
                      busy ||
                      run?.status === 'queued' ||
                      !['planner', 'analyst'].includes(identity.role)
                    }
                    onClick={() =>
                      mutate(async () =>
                        setRun(await post('forecast', { ...params, note: context, bulletinId: noticeId })),
                      )
                    }
                  >
                    Run comparison
                  </Button>
                </div>
                {notices.map((n) => (
                  <div className="striprow" key={n.bulletinId}>
                    <span>
                      <b>{n.bulletinId}</b> · {n.text}
                    </span>
                    {n.eligibleForSteering ? (
                      <Button
                        quiet
                        onClick={() => {
                          setContext(n.text)
                          setNoticeId(n.bulletinId)
                        }}
                      >
                        Use notice
                      </Button>
                    ) : (
                      <small>
                        {n.kind} / {n.status}
                      </small>
                    )}
                  </div>
                ))}
              </Panel>
              <ForecastPlot run={run} />
              {run?.result?.steered && (
                <label className="notice">
                  <input
                    type="checkbox"
                    checked={reviewed === run.id}
                    onChange={(e) => setReviewed(e.target.checked ? run.id : '')}
                  />{' '}
                  I checked the dates and magnitude against the original note and accept this interpretation
                  for the scenario.
                </label>
              )}
              {run?.result?.baseline && (
                <div className="striprow">
                  <span>Apply to this isolated scenario</span>
                  {['baseline', 'steered']
                    .filter((k) => run.result[k])
                    .map((k) => (
                      <Button
                        key={k}
                        disabled={k === 'steered' && reviewed !== run.id}
                        quiet
                        onClick={() => {
                          setDaily('')
                          setSelected({ forecastId: run.id, branch: k, reviewed: k === 'steered' })
                          navigate('Network')
                        }}
                      >
                        Use {k}
                      </Button>
                    ))}
                </div>
              )}
              {runs.length > 0 && (
                <Panel
                  title="Recent comparisons"
                  sub="Select a run to reopen the result for this facility and product."
                >
                  <Grid
                    columns={['Started · IST', 'Source', 'Horizon', 'Run']}
                    rows={runs.map((x) => [
                      stamp(x.createdAt),
                      x.origin,
                      x.horizon + ' days',
                      <Button
                        quiet
                        disabled={busy}
                        onClick={() =>
                          mutate(async () => {
                            setRun(await query('forecast', { id: x.id }))
                            setReviewed('')
                          })
                        }
                      >
                        {x.id.slice(0, 12)}
                      </Button>,
                    ])}
                  />
                </Panel>
              )}
              <Panel title="Observed issues" sub="90 days · missing reports are separate from zero issues">
                <Grid
                  columns={['Coverage', 'Observed days', 'Stockout-censored', 'True zero', 'Missing']}
                  rows={[
                    [
                      rows.length + ' days',
                      ...['observed', 'censored', 'zero', 'missing'].map(
                        (s) => rows.filter((x) => x.quality === s).length,
                      ),
                    ],
                  ]}
                />
              </Panel>
              {a && widgets.Projection}
            </>
          )}
          {page === 'Decisions' && activity && <Decisions {...{ activity, identity, mutate, busy }} />}
          {page === 'Cold chain' && corridor && <Quality {...{ corridor, identity, mutate, busy }} />}
          {page === 'Lineage' && a && (
            <>
              <Panel title="Calculation lineage" sub={session.datasetId + ' · ' + session.historyMode}>
                {contextBlock}
              </Panel>
              <History rows={rows} />
            </>
          )}
          {page === 'Explorer' && a && <Explorer {...{ a, sites, change, registry, notices }} />}
          {['Workshop', 'Ontology'].includes(page) && registry && (
            <Studio
              {...{ registry, identity, mutate, busy, page, a, widgets, products, notices, navigate }}
            />
          )}
          {page === 'Governance' && activity && (
            <>
              <Panel title="Action permissions">
                <Grid
                  columns={['Role', 'Permitted commands']}
                  rows={Object.entries(registry?.actions || {}).map(([r, x]) => [r, x.join(' · ')])}
                />
              </Panel>
              <Panel title="Audit trail" sub="Latest 250 authorized events">
                <Grid
                  columns={['Time · IST', 'Actor', 'Action', 'Object', 'Reason']}
                  rows={activity.events.map((e) => [
                    stamp(e.at),
                    e.role,
                    e.action,
                    e.objectId,
                    e.detail.reason,
                  ])}
                />
              </Panel>
            </>
          )}
        </div>
      </main>
      {agentOpen && !agentPage && (
        <button className="dockScrim" aria-label="Hide agent" onClick={closeAgent} />
      )}
      <div className="agentHost" hidden={!agentOpen && !agentPage}>
        <Suspense fallback={<div className="mapLoading">Loading agent…</div>}>
          <AgentPanel
            {...{ params, identity, a, run, setRun, notices, queued }}
            compact={!agentPage}
            onNavigate={navigate}
            onRefresh={refreshData}
            onScenario={agentScenario}
            onClose={closeAgent}
            onFocus={focus}
            forecastEnabled={session.forecastEnabled}
            productLabel={products.find((x) => x.productId === product)?.label}
          />
        </Suspense>
      </div>
    </div>
  )
}
