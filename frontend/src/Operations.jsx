import ObjectGraph from './ObjectGraph'
import { useState, useEffect } from 'react'
import { post, requestId, fmt, stamp } from './client'
import { Grid, Panel, Button, Fields, Metric, Projection, Sources } from './Widgets'

const steps = {
  DRAFT: ['submit'],
  IN_REVIEW: ['approve', 'reject'],
  RESERVED: ['dispatch', 'cancel'],
  REQUISITIONED: ['cancel'],
  IN_TRANSIT: ['receive'],
  HELD: ['release', 'dispose'],
}
const rights = {
  planner: ['submit', 'cancel'],
  reviewer: ['approve', 'reject'],
  dispatcher: ['dispatch'],
  receiver: ['receive'],
  quality: ['release', 'dispose'],
}
export function Decisions({ activity, identity, mutate, busy }) {
  const [id, setId] = useState(''),
    [reason, setReason] = useState(''),
    [qty, setQty] = useState(''),
    [held, setHeld] = useState(0),
    [condition, setCondition] = useState('good')
  const plan = activity.plans.find((p) => p.id === id) || activity.plans[0]
  const a = plan?.preview,
    total = a?.proposed.reduce((v, x) => v + x.units, 0)
  const take = (action) =>
    mutate(async () => {
      await post('action', {
        id: plan.id,
        version: plan.version,
        action,
        reason,
        received: qty === '' ? total : +qty,
        held: +held,
        condition,
        requestId: requestId(),
      })
      setReason('')
      setQty('')
      setHeld(0)
      setCondition('good')
    }, 'Decision recorded')
  return (
    <>
      <Panel title="Review queue" sub="Proposals are bound to a stock revision. All movements are simulated.">
        <Grid
          columns={['Decision', 'Facility', 'Product', 'Units', 'Version', 'Status', 'Drafted']}
          rows={activity.plans.map((x) => [
            <Button
              quiet
              onClick={() => {
                setId(x.id)
                setReason('')
                setQty('')
                setHeld(0)
                setCondition('good')
              }}
            >
              {x.id}
            </Button>,
            x.preview.position.name,
            x.preview.position.productId,
            fmt(x.preview.proposed.reduce((v, u) => v + u.units, 0)),
            x.version,
            x.status,
            stamp(x.createdAt),
          ])}
          empty="Create a draft from the agent or inventory view to start a review."
        />
      </Panel>
      {plan && (
        <>
          <div className="twocol">
            <Panel title={plan.status.replaceAll('_', ' ')} sub={plan.id}>
              <Fields
                value={{
                  Facility: a.position.name,
                  Product: a.position.productId,
                  Owner: plan.owner,
                  'Forecast model': a.model,
                  'Plan preview': a.previewId,
                  'Proposed units': fmt(total),
                  'Received units': fmt(plan.received),
                  'Held at receipt': fmt(plan.held),
                  'Missing units': fmt(plan.missing),
                }}
              />
              {a.evidence && (
                <details open>
                  <summary>Forecast evidence · {a.evidence.branch}</summary>
                  <pre>{JSON.stringify(a.evidence, null, 2)}</pre>
                </details>
              )}
              {plan.status === 'IN_TRANSIT' && identity.role === 'receiver' && (
                <div className="inputs">
                  <label>
                    Received
                    <input
                      type="number"
                      min={0}
                      max={total}
                      value={qty}
                      placeholder={total}
                      onChange={(e) => setQty(e.target.value)}
                    />
                  </label>
                  <label>
                    Held
                    <input type="number" min={0} value={held} onChange={(e) => setHeld(e.target.value)} />
                  </label>
                  <label>
                    Condition
                    <select value={condition} onChange={(e) => setCondition(e.target.value)}>
                      {['good', 'damaged', 'unknown'].map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </label>
                </div>
              )}
              {steps[plan.status] && (
                <>
                  <label>
                    Decision reason
                    <textarea
                      rows="2"
                      maxLength={400}
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                    />
                  </label>
                  <div className="striprow">
                    {steps[plan.status].map((x) => (
                      <Button
                        key={x}
                        disabled={busy || !rights[identity.role]?.includes(x) || reason.trim().length < 2}
                        onClick={() => take(x)}
                      >
                        {x}
                      </Button>
                    ))}
                  </div>
                  <small>
                    Required role ·{' '}
                    {Object.keys(rights)
                      .filter((k) => rights[k].some((r) => steps[plan.status].includes(r)))
                      .join(' or ')}
                  </small>
                </>
              )}
            </Panel>
            <Projection a={a} />
          </div>
          <Sources a={a} />
          <Panel title="Execution history">
            <Grid
              columns={['Time', 'Action', 'Role', 'Reason']}
              rows={activity.events
                .filter((x) => x.objectId === plan.id)
                .map((x) => [stamp(x.at), x.action, x.role, x.detail.reason])}
            />
          </Panel>
        </>
      )}
      <Panel title="Simulated procurement">
        <Grid
          columns={['Plan', 'Product', 'Quantity', 'Status', 'Action']}
          rows={activity.orders.map((o) => {
            const cmd = { REQUESTED: 'acknowledge', ACKNOWLEDGED: 'ship', SHIPPED: 'accept' }[o.status]
            const receipt = cmd === 'accept'
            return [
              o.sk,
              o.productId,
              fmt(o.units),
              o.status,
              cmd && (
                <Button
                  disabled={busy || identity.role !== (receipt ? 'receiver' : 'procurement')}
                  onClick={() =>
                    mutate(
                      () =>
                        post('order', { action: cmd, verified: receipt, id: o.sk, requestId: requestId() }),
                      'Order updated',
                    )
                  }
                >
                  {receipt ? 'Confirm full inspected receipt' : cmd}
                </Button>
              ),
            ]
          })}
        />
      </Panel>
      <Panel title="Discrepancies">
        <Grid
          columns={['Plan', 'Missing units', 'State']}
          rows={activity.exceptions.map((x) => [x.sk, x.missing, x.status])}
        />
      </Panel>
    </>
  )
}
export function Quality({ corridor: c, identity, mutate, busy }) {
  const [reason, setReason] = useState('')
  return (
    <>
      <div className="metrics">
        {[
          ['Batch quantity', c.totalUnits],
          ['Available', c.availableUnits],
          ['Quality hold', c.heldUnits],
          ['In transit', c.inTransitUnits],
        ].map(([l, v]) => (
          <Metric key={l} title={l} value={fmt(v)} hint={c.productId} />
        ))}
      </div>
      <Panel
        title={c.recalled ? 'Batch recalled' : c.batchId}
        sub="Hyderabad → Odisha · isolated custody exercise"
      >
        <div className="flowline">
          {['Plant 07', 'Regional depot', 'State hub', 'District stores', 'Facilities'].map((n) => (
            <span key={n}>{n}</span>
          ))}
        </div>
        <Grid
          columns={['Custodian', 'Shipment', 'Quantity', 'Status', 'Usable']}
          rows={c.locations.map((l) => [
            l.name,
            l.shipmentId,
            fmt(l.units),
            l.status,
            l.allocatable ? 'Yes' : 'No',
          ])}
        />
        {!c.recalled && (
          <div className="inputs">
            <label>
              Quality reason
              <input
                type="text"
                placeholder="Document the incident"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
            </label>
            <Button
              disabled={identity.role !== 'quality' || busy || reason.trim().length < 2}
              onClick={() =>
                mutate(
                  () => post('recall', { reason, requestId: requestId() }),
                  'Every batch descendant is blocked',
                )
              }
            >
              Recall batch
            </Button>
          </div>
        )}
      </Panel>
      <Panel title="Shipment genealogy">
        <Grid
          columns={['Shipment', 'Package', 'From', 'To', 'Units', 'Status']}
          rows={c.legs.map((l) => [l.shipmentId, l.packageId, l.fromName, l.toName, fmt(l.units), l.status])}
        />
      </Panel>
      <Panel title="Notices">
        <Grid
          columns={['Time', 'Kind', 'Evidence']}
          rows={c.bulletins.map((n) => [stamp(n.publishedAt), n.kind, n.text])}
        />
      </Panel>
    </>
  )
}
export function RouteLab({ position }) {
  const [blocked, setBlocked] = useState([]),
    [route, setRoute] = useState(null),
    [error, setError] = useState('')
  const { facilityId, productId } = position
  useEffect(() => {
    let live = true
    setError('')
    post('routes', { facilityId, productId, closed: blocked })
      .then((r) => {
        if (live) setRoute(r)
      })
      .catch((e) => {
        if (live) setError(e.message)
      })
    return () => {
      live = false
    }
  }, [facilityId, productId, blocked])
  const result = route?.current,
    base = route?.normal
  return (
    <Panel
      title="Upstream resupply"
      sub="Test an interruption along the fastest replenishment path. Existing dispatches and emergency transfer plans stay unchanged."
    >
      {error && <div role="alert">{error}</div>}
      {route && (
        <>
          <div className="striprow">
            <span>
              {route.supplier} · {route.storage} · usual transit {fmt(base?.minutes)} min
            </span>
            {result ? (
              <b>
                {fmt(result.minutes / 60)} h · bottleneck {fmt(result.capacity)} units
              </b>
            ) : (
              <strong>Destination disconnected</strong>
            )}
          </div>
          {blocked.length > 0 && (
            <div className="striprow">
              {blocked.map((id) => (
                <Button quiet key={id} onClick={() => setBlocked((old) => old.filter((x) => x !== id))}>
                  Reopen {id}
                </Button>
              ))}
            </div>
          )}
          {result && (
            <>
              <div className="flowline">
                {[result.legs[0].from, ...result.legs.map((x) => x.to)].map((id) => (
                  <span key={id}>{id}</span>
                ))}
              </div>
              <Grid
                columns={['Lane', 'Mode', 'Transit', 'Wait', 'Capacity', 'Scenario']}
                rows={result.legs.map((x) => [
                  x.segmentId,
                  x.mode,
                  fmt(x.minutes) + ' min',
                  fmt(x.wait) + ' min',
                  fmt(x.capacity),
                  <Button quiet onClick={() => setBlocked((old) => old.concat(x.segmentId))}>
                    Block lane
                  </Button>,
                ])}
              />
            </>
          )}
        </>
      )}
    </Panel>
  )
}
export function Explorer({ a, sites, change, notices }) {
  const [search, setSearch] = useState('')
  const objects = Object.entries(a.derived.objects)
  return (
    <>
      <Panel
        title="Object explorer"
        sub="Service sites in the selected district"
        action={
          <input
            type="text"
            aria-label="Find a facility"
            placeholder="Search name or ID"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        }
      >
        <Grid
          columns={['Facility', 'Name', 'Type', 'Store', 'Owner']}
          rows={sites
            .filter((s) => (s.name + s.facilityId).toLowerCase().includes(search.toLowerCase()))
            .map((s) => [
              <Button quiet onClick={() => change('facility', s.facilityId)}>
                {s.facilityId}
              </Button>,
              s.name,
              s.type,
              s.storeId,
              s.ownerId,
            ])}
        />
      </Panel>
      <RouteLab key={a.position.facilityId + a.position.productId} position={a.position} />
      <Panel title="Linked objects">
        <div className="flowline">
          {[a.position.storeId, a.position.facilityId, a.position.productId, a.position.lotId].map((n) => (
            <span key={n}>{n}</span>
          ))}
        </div>
        <Grid
          columns={['Object', 'Linked by', 'Value']}
          rows={[
            [a.position.shipmentId, 'Supplies', fmt(a.position.deliveryUnits) + ' units'],
            ...a.candidates.map((s) => [s.segmentId, 'Lane from ' + s.facilityId, s.reason]),
            ...notices.map((n) => [n.bulletinId, 'Affects ' + n.targetId, n.text]),
          ]}
        />
      </Panel>
      {objects.map(([k, rows]) => (
        <Panel key={k} title={k}>
          <Grid
            columns={Object.keys(rows[0] || {})}
            rows={rows.map((r) =>
              Object.values(r).map((v) => (typeof v === 'object' ? JSON.stringify(v) : String(v))),
            )}
          />
        </Panel>
      ))}
    </>
  )
}
const recipes = {
  rule: { metric: 'reserveGap', threshold: 500 },
  module: { widgets: ['Stock', 'Projection', 'Sources'] },
  pipeline: { steps: ['observed', 'lastWeek'] },
  logic: { steps: ['position', 'projection', 'candidates', 'requisition'] },
}
export function Studio({
  registry: r,
  identity,
  mutate,
  busy,
  page,
  a,
  widgets,
  products,
  notices,
  navigate,
}) {
  const schema = page === 'Ontology'
  const [name, setName] = useState(''),
    [kind, setKind] = useState('rule')
  const [spec, setSpec] = useState(JSON.stringify(recipes.rule, null, 2))
  const [src, setSrc] = useState('Position'),
    [target, setTarget] = useState('Batch'),
    [relation, setRelation] = useState('tracks')
  const [card, setCard] = useState('N:1'),
    [properties, setProperties] = useState(['available', 'held'])
  const source = r.types.find((x) => x.name === src)
  const submit = () =>
    mutate(async () => {
      const payload = schema
        ? {
            source: src,
            key: source.fields[0],
            title: source.title,
            target,
            relation,
            cardinality: card,
            fields: properties,
          }
        : JSON.parse(spec)
      await post('define', { name, kind: schema ? 'schema' : kind, spec: payload })
      setName('')
    }, 'Draft created. A separate reviewer can publish it.')
  return (
    <>
      {schema && <ObjectGraph registry={r} preview={a} {...{ products, notices, navigate }} />}
      <Panel
        title={schema ? 'Define a linked object' : 'Configure a workspace artifact'}
        sub="Create an isolated draft, then publish under a separate reviewer identity."
      >
        <div className="inputs">
          <label>
            API name
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={schema ? 'StockView' : 'DistrictAlert'}
            />
          </label>
          {schema ? (
            <>
              <label>
                Source
                <select
                  value={src}
                  onChange={(e) => {
                    setSrc(e.target.value)
                    setProperties([])
                  }}
                >
                  {['Position', 'Facility', 'Issue', 'Lane', 'Batch'].map((n) => (
                    <option key={n}>{n}</option>
                  ))}
                </select>
              </label>
              <label>
                Link name
                <input type="text" value={relation} onChange={(e) => setRelation(e.target.value)} />
              </label>
              <label>
                Target
                <select value={target} onChange={(e) => setTarget(e.target.value)}>
                  {r.types
                    .filter((o) => !o.source)
                    .map((o) => (
                      <option key={o.name}>{o.name}</option>
                    ))}
                </select>
              </label>
              <label>
                Cardinality
                <select value={card} onChange={(e) => setCard(e.target.value)}>
                  {['1:1', '1:N', 'N:1', 'N:M'].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
            </>
          ) : (
            <label>
              Artifact
              <select
                value={kind}
                onChange={(e) => {
                  setKind(e.target.value)
                  setSpec(JSON.stringify(recipes[e.target.value], null, 2))
                }}
              >
                {Object.keys(recipes).map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
          )}
        </div>
        {schema ? (
          <div className="tokens">
            {source.fields.map((f) => (
              <button
                key={f}
                aria-pressed={properties.includes(f)}
                onClick={() =>
                  setProperties((old) => (old.includes(f) ? old.filter((x) => x !== f) : old.concat(f)))
                }
              >
                {f}
              </button>
            ))}
          </div>
        ) : (
          <textarea className="code" rows={6} value={spec} onChange={(e) => setSpec(e.target.value)} />
        )}
        <div className="striprow">
          <small>Builder access · steward</small>
          <Button disabled={busy || identity.role !== 'steward' || !name} onClick={submit}>
            Create branch
          </Button>
        </div>
      </Panel>
      <Panel title="Version history" sub="Select an artifact to inspect its definition">
        <Grid
          columns={['Name', 'Type', 'Version', 'State', 'Review']}
          rows={r.branches.map((b) => [
            <details>
              <summary>{b.name}</summary>
              <pre>{JSON.stringify(b.spec, null, 2)}</pre>
            </details>,
            b.kind,
            b.version,
            b.status,
            b.status === 'DRAFT' ? (
              <Button
                disabled={identity.role !== 'reviewer' || busy}
                onClick={() => mutate(() => post('publish', { key: b.sk }), 'Published')}
              >
                Publish
              </Button>
            ) : (
              b.reviewer
            ),
          ])}
        />
      </Panel>
      {!schema && a && (
        <>
          {a.derived.modules.map((m) => (
            <Panel title={m.name} key={m.name}>
              {m.widgets.map((w, i) => (
                <div key={i}>{widgets[w]}</div>
              ))}
            </Panel>
          ))}
          {Object.entries(a.derived.analyses).map(([k, v]) => (
            <Panel title={k} key={k}>
              <pre>{JSON.stringify(v, null, 2)}</pre>
            </Panel>
          ))}
        </>
      )}
    </>
  )
}
