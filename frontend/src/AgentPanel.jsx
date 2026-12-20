import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  ChartNoAxesCombined,
  Check,
  ChevronDown,
  CircleAlert,
  CircleCheck,
  Clock3,
  FileCheck2,
  GitFork,
  Globe2,
  History,
  LoaderCircle,
  MapPin,
  Maximize2,
  Route,
  SquarePen,
  TriangleAlert,
  X,
} from 'lucide-react'
import { fmt, post, query, requestId } from './client'
import LineChart from './components/LineChart'
import './agent-panel.css'

const views = [
  'Network',
  'Inventory',
  'Allocation',
  'Decisions',
  'Cold chain',
  'Forecast lab',
  'Explorer',
  'Lineage',
  'Ontology',
  'Workshop',
  'Governance',
]
const inspect = {
  Forecast: 'Forecast lab',
  Decision: 'Decisions',
  Event: 'Governance',
  Issue: 'Lineage',
  Facility: 'Explorer',
  Product: 'Explorer',
  Lane: 'Explorer',
  Advisory: 'Explorer',
  Batch: 'Explorer',
  Shipment: 'Explorer',
  Position: 'Inventory',
  Disruption: 'Network',
}
const forecastQuestion = 'Forecast demand at this facility and report the result.'

function Spark() {
  return (
    <svg
      className="oa-spark"
      width="21"
      height="21"
      viewBox="0 0 24 24"
      fill="currentColor"
      aria-hidden="true"
    >
      <path d="M9.8 2.8C11 9.6 12.5 11.1 19 12.4C12.5 13.8 11 15.2 9.8 22C8.3 15.2 7 13.8.5 12.4C7 11.1 8.3 9.6 9.8 2.8Z" />
      <path d="M18.7 0C19.5 3.5 20.3 4.3 24 5C20.3 5.7 19.5 6.5 18.7 10C18 6.5 17.3 5.7 13.6 5C17.3 4.3 18 3.5 18.7 0Z" />
    </svg>
  )
}

function ToolButton({ label, icon: Icon, ...props }) {
  return (
    <button type="button" className="oa-icon" aria-label={label} title={label} {...props}>
      <Icon size={16} />
    </button>
  )
}

function Focus({ a, productLabel }) {
  const p = a.position
  return (
    <details className="oa-focus">
      <summary>
        <MapPin size={16} />
        <span>
          <strong>{p.name}</strong>
          <span>{productLabel || p.productId}</span>
        </span>
        <ChevronDown className="oa-chevron" size={14} />
      </summary>
      <dl>
        <dt>Facility</dt>
        <dd>{p.facilityId}</dd>
        <dt>Product</dt>
        <dd>{p.productId}</dd>
        <dt>Available</dt>
        <dd>{fmt(p.available)} units</dd>
        <dt>Additional delay</dt>
        <dd>{a.params.delay} days</dd>
        <dt>Closed lanes</dt>
        <dd>{a.params.closed.length}</dd>
        <dt>Demand</dt>
        <dd>{a.model}</dd>
      </dl>
    </details>
  )
}

function Gap({ before, after }) {
  const max = Math.max(before, after)
  if (!max) return null
  return (
    <div className="oa-gap">
      <div className="oa-caption">Peak reserve gap · units</div>
      {[
        ['Current', before],
        ['With transfers', after],
      ].map(([name, value]) => (
        <div key={name}>
          <span>{name}</span>
          <div>
            <i style={{ width: (value * 100) / max + '%' }} />
          </div>
          <b>{fmt(value)}</b>
        </div>
      ))}
    </div>
  )
}

function Briefing({ a, ask, addForecast, canForecast, running, national, onNavigate }) {
  const { before, after, days, proposed, position } = a
  const units = proposed.reduce((n, line) => n + line.units, 0)
  const gap = before.reserveGap
  const points = (projection) => projection.points.map(({ day, units }) => ({ x: day, y: units }))
  const options = [
    ...(national
      ? [[Globe2, 'Review disruptions across India', 'Which disruptions affect the network across India?']]
      : []),
    [
      GitFork,
      gap ? 'Plan relief transfers' : 'Test a 7-day delay',
      gap
        ? 'Which sources can cover the gap? Recommend a transfer plan.'
        : 'What if shipments are delayed by 7 days? Recommend a plan.',
    ],
    [Route, 'Trace the supply route', 'Trace the supplier route and explain risks.'],
    ...(canForecast && !running ? [[ChartNoAxesCombined, 'Forecast demand']] : []),
    [History, 'Check decision updates', 'Give me a decision update.'],
  ]
  return (
    <div className="oa-start">
      <section className="oa-brief">
        <div className="oa-brief-title">
          {gap ? (
            <span>
              <TriangleAlert size={15} />
              Reserve at risk
            </span>
          ) : (
            <span className="oa-ok">
              <CircleCheck size={15} />
              Reserve covered
            </span>
          )}
          <span>{days}-day outlook</span>
        </div>
        <p>
          {units > 0 ? (
            <>
              Moving <strong>{fmt(units)} units</strong> from{' '}
              {proposed.length === 1 ? proposed[0].name : proposed.length + ' sources'} would
              {after.unmet ? (
                <>
                  {' '}
                  leave <strong>{fmt(after.unmet)} units</strong> of demand unmet
                </>
              ) : (
                <> cover projected demand</>
              )}{' '}
              before the next delivery.
            </>
          ) : gap ? (
            <>
              The projected shortfall is <strong>{fmt(gap)} units</strong> including reserve. No transfers are
              proposed.
            </>
          ) : (
            <>
              This site has <strong>{fmt(position.available)} units</strong> available. Projected stock stays
              at or above the reserve of {fmt(position.reserve)} until delivery.
            </>
          )}
        </p>
        {units > 0 && <Gap before={gap} after={after.reserveGap} />}
      </section>
      <section className="oa-tasks">
        <div className="oa-caption">Suggested tasks</div>
        {options.map(([Icon, title, question]) => (
          <button key={title} type="button" onClick={() => (question ? ask(question) : addForecast())}>
            <Icon size={16} />
            {title}
            <ArrowUpRight size={14} />
          </button>
        ))}
      </section>
      <section className="oa-inventory">
        <div className="oa-brief-title">
          <strong>Inventory before delivery</strong>
          <button className="oa-link" onClick={() => onNavigate('Inventory')}>
            Inspect inventory <ArrowUpRight size={14} />
          </button>
        </div>
        <LineChart
          series={[
            { id: 'current', label: 'Committed', color: '#d97326', points: points(before) },
            ...(units
              ? [{ id: 'plan', label: 'With transfers', color: '#3576d3', points: points(after) }]
              : []),
          ]}
          refLines={[{ y: position.reserve, label: 'Reserve ' + fmt(position.reserve) }]}
          height={184}
          xMax={days}
          formatX={(x) => 'D+' + fmt(x)}
          formatY={fmt}
          xTitle="Days from cutoff"
          yTitle="Usable units"
          tableCaption="Inventory before the next delivery"
        />
      </section>
    </div>
  )
}

// A completed job supersedes the initial queue notice, while the expandable
// trace still records the original tool response.
function updateForecast(turn, run) {
  if (turn.run?.id !== run.id || turn.run.status !== 'queued' || run.status === 'queued') return turn
  const status = run.status === 'failed' ? 'failed' : run.result?.steered ? 'review' : 'complete'
  const notice =
    run.status === 'failed'
      ? 'The forecast failed. Check Forecast lab before retrying.'
      : 'Forecast ready. The proposal still uses the selected scenario.'
  return {
    ...turn,
    run,
    answer: turn.answer
      .split('\n')
      .map((line) => (line.startsWith('Chronos-3 forecast ' + run.id.slice(0, 8)) ? notice : line))
      .join('\n'),
    plan: turn.plan.map((step) => (step.agent === 'Forecast' ? { ...step, status } : step)),
    evidence: turn.evidence.map((item) =>
      item.type === 'Forecast' && item.id === run.id
        ? { ...item, detail: run.origin + ' · ' + run.status }
        : item,
    ),
  }
}

function Activity({ reply, onNavigate }) {
  const { plan = [], trace = [], evidence = [] } = reply
  return (
    <div className="oa-activity">
      {plan.length > 0 && (
        <details>
          <summary>
            <GitFork size={14} />
            Plan · {plan.length} {plan.length === 1 ? 'step' : 'steps'}
            <ChevronDown size={14} className="oa-chevron" />
          </summary>
          <ol>
            {plan.map((step, i) => {
              const tool = trace[i]
              const status = step.status === 'review' ? 'For review' : step.status
              return (
                <li key={i}>
                  <details className="oa-tool">
                    <summary>
                      {step.status === 'complete' ? <Check size={14} /> : <Clock3 size={14} />}
                      <span>
                        <strong>{step.agent}</strong> · {status}
                        <br />
                        {step.title}
                      </span>
                      <ChevronDown size={13} className="oa-chevron" />
                    </summary>
                    <p>{tool.summary}</p>
                    {tool.output.links?.map(({ source, relation, target, count }, i) => (
                      <div className="oa-path" key={i}>
                        <strong>{source}</strong> {relation} <strong>{target}</strong> × {count}
                      </div>
                    ))}
                    <details>
                      <summary>
                        <ChevronDown size={13} className="oa-chevron" />
                        {tool.tool}
                      </summary>
                      <pre>{JSON.stringify(tool.output, null, 2)}</pre>
                    </details>
                  </details>
                </li>
              )
            })}
          </ol>
        </details>
      )}
      {evidence.length > 0 && (
        <details>
          <summary>
            <FileCheck2 size={14} />
            Sources · {evidence.length}
            <ChevronDown size={14} className="oa-chevron" />
          </summary>
          {evidence.map((item, i) => (
            <div className="oa-source" key={i}>
              <strong>{item.label}</strong>
              <p>{item.detail}</p>
              <code>{item.id}</code>
              {inspect[item.type] && (
                <button className="oa-link" onClick={() => onNavigate(inspect[item.type])}>
                  {inspect[item.type]}
                  <ArrowUpRight size={13} />
                </button>
              )}
            </div>
          ))}
        </details>
      )}
    </div>
  )
}

function Forecast({ run, onOpen }) {
  const data = run.result?.steered || run.result?.baseline
  const waiting = run.status === 'queued'
  const Icon = waiting ? LoaderCircle : data ? ChartNoAxesCombined : CircleAlert
  return (
    <div className="oa-run">
      <div role="status">
        <Icon size={16} className={waiting ? 'oa-spin' : ''} />
        <strong>{run.horizon}-day forecast</strong>
        <span>{run.status === 'control' ? 'Local control' : run.status}</span>
      </div>
      {data?.length > 0 && (
        <p>
          {run.result.steered ? 'Steered' : 'Baseline'} daily median · {fmt(data[0].p50)} units on day 1,{' '}
          {fmt(data.at(-1).p50)} on day {data.length}.
        </p>
      )}
      <button className="oa-link" onClick={onOpen}>
        {waiting ? 'Track in Forecast lab' : 'Open Forecast lab'}
        <ArrowRight size={13} />
      </button>
    </div>
  )
}

function Recommendation({
  reply,
  a,
  onScenario,
  saveDraft,
  saving,
  saved,
  latest,
  identity,
  onNavigate,
  onFocus,
}) {
  const { decision, actions = [] } = reply
  const [review, setReview] = useState(false)
  const action = actions.find((x) => x.kind === 'draft' && x.requiresApproval && x.body?.previewId)
  const changed = latest && Number.isInteger(decision?.delay) && decision.delay !== a.params.delay
  const canSave =
    latest &&
    !saved &&
    identity.role === 'planner' &&
    decision &&
    action &&
    action.body.facilityId === a.position.facilityId &&
    action.body.productId === a.position.productId
  const links = actions.filter(
    (x) => x.kind === 'view' && views.includes(x.view) && !(reply.run && x.view === 'Forecast lab'),
  )
  return (
    <>
      {decision && (
        <section className="oa-decision">
          <strong>{decision.title}</strong>
          <p>{decision.summary}</p>
          {changed && (
            <button
              className="oa-link"
              disabled={saving}
              onClick={() => onScenario({ delay: decision.delay })}
            >
              Set extra delay to {decision.delay} {decision.delay === 1 ? 'day' : 'days'}
              <ArrowRight size={13} />
            </button>
          )}
          {canSave && !review && (
            <button className="oa-primary" onClick={() => setReview(true)}>
              Review proposal
              <ArrowRight size={14} />
            </button>
          )}
          {canSave && review && (
            <div className="oa-review">
              <strong>
                {a.position.name} · {a.position.productId}
              </strong>
              <p>
                Extra delay of {decision.delay} days · {decision.days} days to receipt
              </p>
              {action.body.closed?.length > 0 && <p>Closed lanes · {action.body.closed.join(', ')}</p>}
              {action.body.dailyUse > 0 && <p>Daily use override · {fmt(action.body.dailyUse)} units</p>}
              {action.body.forecastId && (
                <p>
                  {action.body.branch} forecast · {action.body.forecastId}
                </p>
              )}
              {decision.lines.map((line) => (
                <div key={line.segmentId}>
                  <b>{fmt(line.units)} units</b> from {line.name}
                  <code>
                    {line.lot} · {fmt(Math.round(line.arrival * 1440))} min
                  </code>
                </div>
              ))}
              {decision.requisition > 0 && <p>Request {fmt(decision.requisition)} additional units.</p>}
              <Gap before={decision.gap} after={decision.afterGap} />
              <p>Saving creates a draft. Stock stays unchanged until independent approval.</p>
              <div className="oa-buttons">
                <button className="oa-primary" disabled={saving} onClick={() => saveDraft(action.body)}>
                  {saving ? 'Saving…' : 'Save draft'}
                </button>
                <button className="oa-link" disabled={saving} onClick={() => setReview(false)}>
                  Cancel
                </button>
              </div>
            </div>
          )}
          {saved && (
            <div className="oa-ok" role="status">
              <Check size={15} /> Draft saved
            </div>
          )}
        </section>
      )}
      {onFocus &&
        actions
          .filter((x) => x.kind === 'focus' && x.stateCode)
          .map(({ label, stateCode, districtCode, facilityId }) => (
            <button
              key={facilityId || districtCode || stateCode}
              className="oa-inspect"
              onClick={() => onFocus({ stateCode, districtCode, facilityId })}
            >
              <MapPin size={15} />
              {label}
              <ArrowUpRight size={14} />
            </button>
          ))}
      <div className="oa-buttons">
        {links.map((item) => (
          <button key={item.view} className="oa-link" onClick={() => onNavigate(item.view)}>
            {item.label}
            <ArrowUpRight size={13} />
          </button>
        ))}
      </div>
    </>
  )
}

function Composer({
  last,
  locked,
  pending,
  running,
  canForecast,
  forecastEnabled,
  notices,
  question,
  setQuestion,
  forecast,
  editForecast,
  ask,
  reset,
  input,
}) {
  const blocked = locked || pending || (!question.trim() && !forecast) || (forecast && running)
  const send = () => {
    if (!blocked) ask(question.trim() || forecastQuestion, forecast)
  }
  if (last?.turn >= 8)
    return (
      <div className="oa-limit">
        <span>This thread reached eight turns.</span>
        <button className="oa-link" onClick={reset}>
          Start a new thread
          <ArrowRight size={14} />
        </button>
      </div>
    )
  return (
    <form
      className="oa-composer"
      onSubmit={(e) => {
        e.preventDefault()
        send()
      }}
    >
      {forecast && (
        <section className="oa-forecast">
          <div>
            <strong>{forecastEnabled ? 'Chronos-3' : '7-day control'}</strong>
            <select
              aria-label="Forecast horizon"
              value={forecast.horizon}
              onChange={(e) => editForecast({ ...forecast, horizon: +e.target.value })}
            >
              {[7, 14, 28, 42, 56].map((days) => (
                <option value={days} key={days}>
                  {days} days
                </option>
              ))}
            </select>
            <ToolButton label="Remove forecast" icon={X} onClick={() => editForecast(null)} />
          </div>
          {forecastEnabled ? (
            <>
              <textarea
                rows={2}
                aria-label="Steering note"
                maxLength={1000}
                value={forecast.note}
                placeholder="Optional steering note with dates and expected demand…"
                onChange={(e) => editForecast({ horizon: forecast.horizon, note: e.target.value })}
              />
              {notices
                .filter((n) => n.eligibleForSteering)
                .map((n) => (
                  <button
                    className="oa-link"
                    type="button"
                    key={n.bulletinId}
                    title={n.text}
                    onClick={() => editForecast({ ...forecast, note: n.text, bulletinId: n.bulletinId })}
                  >
                    {forecast.bulletinId === n.bulletinId ? <Check size={13} /> : null}
                    {forecast.bulletinId === n.bulletinId ? 'Using' : 'Use'} notice {n.bulletinId}
                  </button>
                ))}
            </>
          ) : (
            <p>Text steering is available in the AWS workspace.</p>
          )}
        </section>
      )}
      <div className="oa-editor">
        <textarea
          ref={input}
          rows={2}
          maxLength={1000}
          aria-label="Ask the operations agent"
          placeholder={
            forecast
              ? 'Add a question about this forecast…'
              : last
                ? 'Ask a follow-up…'
                : 'Ask about this supply chain…'
          }
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              send()
            }
          }}
        />
        <div>
          {canForecast && (
            <button
              type="button"
              className="oa-mode"
              aria-pressed={!!forecast}
              disabled={locked || pending || running}
              title={running ? 'Forecast already queued' : 'Configure a forecast'}
              onClick={() => editForecast(forecast ? null : { horizon: 28, note: '' })}
            >
              <ChartNoAxesCombined size={14} />
              Forecast
            </button>
          )}
          {question.length > 850 && <span>{question.length}/1000</span>}
          <button
            className="oa-submit"
            aria-label={forecast ? 'Run forecast' : 'Send message'}
            disabled={!!blocked}
          >
            {forecast && 'Run forecast'}
            <ArrowUp size={17} />
          </button>
        </div>
      </div>
    </form>
  )
}

function Session({
  params,
  identity,
  a,
  run,
  setRun,
  onNavigate,
  onRefresh,
  compact,
  onClose,
  onScenario,
  onFocus,
  notices = [],
  forecastEnabled,
  queued,
  productLabel,
}) {
  const [turns, setTurns] = useState([])
  const [question, setQuestion] = useState('')
  const [forecast, editForecast] = useState(null)
  const [pending, setPending] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const input = useRef(null)
  const scroll = useRef(null)
  const active = useRef(true)
  const last = turns.at(-1)
  const running = run?.status === 'queued'
  const canForecast = ['planner', 'analyst'].includes(identity.role)
  const ready =
    a?.position.facilityId === params.facilityId &&
    a?.position.productId === params.productId &&
    !!params.facilityId &&
    !!params.productId
  const locked = !ready || queued || saving

  // The server binds a conversation to one facility and product. Ignore late replies after a scope change.
  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
    }
  }, [])
  useEffect(() => {
    const log = scroll.current
    const latest = log.querySelector('.oa-turn:last-child')
    if (pending || error) log.scrollTop = log.scrollHeight
    else if (latest) log.scrollTop = latest.offsetTop
    else log.scrollTop = 0
  }, [pending, turns.length, error])
  useEffect(() => {
    if (!run || running) return
    setTurns((old) => old.map((turn) => updateForecast(turn, run)))
  }, [run, running])

  function reset() {
    setTurns([])
    editForecast(null)
    setQuestion('')
    setError('')
  }

  async function ask(text, options = null) {
    if (!text || pending || locked || (options && (!canForecast || running))) return
    setError('')
    setPending(text)
    if (text === question.trim() || options) {
      setQuestion('')
      editForecast(null)
    }
    try {
      const reply = await post('ask', {
        ...params,
        question: text,
        threadId: last?.threadId,
        steer: !!options,
        ...options,
      })
      if (!active.current) return
      setTurns((old) => [...old, { ...reply, question: text, request: requestId() }])
      if (reply.run) setRun(reply.run)
    } catch (e) {
      if (!active.current) return
      setError(e.message)
      setQuestion((draft) => draft || text)
      editForecast(options)
    } finally {
      if (active.current) setPending('')
    }
  }

  async function openReference(reply, view) {
    if (view !== 'Forecast lab') return onNavigate(view)
    const id = reply.run?.id || reply.evidence?.find((item) => item.type === 'Forecast')?.id
    if (id && id !== run?.id) {
      if (running) {
        setError('A forecast is still running. Wait for it to finish before opening an earlier comparison.')
        return
      }
      try {
        const record =
          reply.run && reply.run.status !== 'queued' ? reply.run : await query('forecast', { id })
        if (!active.current) return
        setRun(record)
      } catch (e) {
        if (active.current) setError(e.message)
        return
      }
    }
    onNavigate(view)
  }

  async function saveDraft(body) {
    if (saving || pending || queued || last.saved) return
    setSaving(true)
    setError('')
    try {
      await post('draft', { ...body, requestId: last.request })
      if (!active.current) return
      setTurns((old) => old.map((turn) => (turn.request === last.request ? { ...turn, saved: true } : turn)))
      onRefresh()
      onNavigate('Decisions')
    } catch (e) {
      if (active.current) setError(e.message)
    } finally {
      if (active.current) setSaving(false)
    }
  }

  return (
    <section className="oa-panel" aria-label="Operations agent">
      <div className="oa-head">
        <Spark />
        <h2>Operations agent</h2>
        {last && (
          <ToolButton label="New thread" icon={SquarePen} onClick={reset} disabled={!!pending || saving} />
        )}
        {compact && (
          <ToolButton label="Expand agent" icon={Maximize2} onClick={() => onNavigate('Planner')} />
        )}
        {onClose && <ToolButton label="Close agent" icon={X} onClick={onClose} />}
      </div>
      <div className="oa-scope">
        {ready ? <Focus a={a} productLabel={productLabel} /> : <div role="status">Loading facility…</div>}
      </div>
      <div className="oa-scroll" ref={scroll}>
        <div className="oa-log" role="log" aria-label="Conversation">
          {!last && !pending && ready && !queued && (
            <Briefing
              {...{ a, ask, canForecast, running, onNavigate }}
              national={!identity.stateCode && !identity.districtCode}
              addForecast={() => {
                editForecast({ horizon: 28, note: '' })
                input.current?.focus()
              }}
            />
          )}
          {turns.map((reply) => (
            <article className="oa-turn" key={reply.request}>
              <div className="oa-question">{reply.question}</div>
              <div className="oa-author">
                <Spark />
                Operations agent<span>{reply.model}</span>
              </div>
              <Activity reply={reply} onNavigate={(view) => openReference(reply, view)} />
              <p className="oa-answer">
                {reply.answer
                  .split('\n')
                  .filter((line) => line !== reply.decision?.summary)
                  .join('\n')}
              </p>
              {reply.run && (
                <Forecast
                  run={reply.run.id === run?.id ? run : reply.run}
                  onOpen={() => openReference(reply, 'Forecast lab')}
                />
              )}
              {ready && (
                <Recommendation
                  {...{ reply, a, onScenario, saveDraft, saving, identity, onFocus }}
                  onNavigate={(view) => openReference(reply, view)}
                  latest={reply === last && !pending && !queued}
                  saved={reply.saved}
                />
              )}
            </article>
          ))}
          {pending && <div className="oa-question">{pending}</div>}
          {(pending || queued) && (
            <div className="oa-progress" role="status">
              <LoaderCircle size={15} className="oa-spin" />
              {pending ? 'Running analysis…' : 'Updating scenario…'}
            </div>
          )}
          {error && (
            <div className="oa-error" role="alert">
              <CircleAlert size={16} />
              {error}
            </div>
          )}
        </div>
      </div>
      <div className="oa-foot">
        {run && running && (
          <button className="oa-link" onClick={() => onNavigate('Forecast lab')}>
            <Clock3 size={14} /> Forecast queued · Track progress
            <ArrowUpRight size={13} />
          </button>
        )}
        <Composer
          {...{
            last,
            locked,
            pending: !!pending,
            running,
            canForecast,
            forecastEnabled,
            notices,
            question,
            setQuestion,
            forecast,
            editForecast,
            ask,
            reset,
            input,
          }}
        />
      </div>
    </section>
  )
}

export default function AgentPanel(props) {
  const { identity, params } = props
  return <Session key={[identity.id, params.facilityId, params.productId].join('/')} {...props} />
}
