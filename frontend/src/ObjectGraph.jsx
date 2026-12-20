import { useState } from 'react'
import {
  Boxes,
  Building2,
  Database,
  MapPin,
  GitFork,
  ArrowRight,
  ArrowLeft,
  ChevronRight,
  Store,
  Warehouse,
  Truck,
  Package,
  Flag,
  Receipt,
  BookOpen,
  FileWarning,
  ClipboardList,
  Route,
  ChartNoAxesCombined,
  Pill,
  Link2,
  KeyRound,
  ArrowUpRight,
  Activity,
} from 'lucide-react'
import './object-graph.css'

const types = {
  Jurisdiction: [MapPin, 'area'],
  District: [MapPin, 'area'],
  Facility: [Building2, 'area'],
  Store: [Store, 'area'],
  Position: [Warehouse, 'stock'],
  Batch: [Package, 'stock'],
  Product: [Pill, 'stock'],
  Issue: [Activity, 'signal'],
  Forecast: [ChartNoAxesCombined, 'signal'],
  Advisory: [Flag, 'signal'],
  Disruption: [FileWarning, 'signal'],
  Decision: [ClipboardList, 'work'],
  Requisition: [Receipt, 'work'],
  Event: [BookOpen, 'work'],
  Discrepancy: [FileWarning, 'work'],
  Lane: [Route, 'flow'],
  Shipment: [Truck, 'flow'],
}
function Symbol({ name }) {
  const [Icon, tone] = types[name] || [Boxes, 'stock']
  return (
    <span className={'graphIcon ' + tone}>
      <Icon size={17} />
    </span>
  )
}
function Arm({ rows, side, onSelect, graphHeight }) {
  const right = side === 'outgoing'
  return (
    <div className={'graphArm ' + side}>
      <svg
        height={graphHeight}
        width="100%"
        viewBox={'0 0 300 ' + graphHeight}
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        {rows.map(({ relation }, i) => {
          const y = graphHeight / 2 + (i - (rows.length - 1) / 2) * 68
          return (
            <path
              key={i}
              className="graphArc"
              fill="none"
              d={
                right
                  ? 'M0 ' + graphHeight / 2 + ' C45 ' + graphHeight / 2 + ' 24 ' + y + ' 154 ' + y
                  : 'M146 ' + y + ' C276 ' + y + ' 255 ' + graphHeight / 2 + ' 300 ' + graphHeight / 2
              }
            />
          )
        })}
      </svg>
      {rows.map(({ source, target, relation, cardinality }) => {
        const name = right ? target : source
        const card = (
          <span className="typeTile">
            <Symbol name={name} />
            <span>{name}</span>
          </span>
        )
        return (
          <button
            key={[source, target, relation].join('/')}
            onClick={() => onSelect(name)}
            aria-label={source + ' ' + relation + ' ' + target}
            title={source + ' → ' + relation + ' → ' + target + ' (' + cardinality + ')'}
          >
            {!right && card}
            <span className="graphRelation">
              <span>{relation}</span>
              <b>{cardinality}</b>
              <ArrowRight size={13} />
            </span>
            {right && card}
          </button>
        )
      })}
    </div>
  )
}

export default function ObjectGraph({ registry: r, preview, products, notices, navigate }) {
  const [path, setPath] = useState(['Position'])
  const [prop, setProp] = useState(null)
  const pick = (name) => {
    if (name === path.at(-1)) {
      if (name === 'Position') navigate('Allocation')
      return
    }
    setProp(null)
    setPath((old) => [...old.slice(-5), name])
  }
  const back = (index) => {
    setPath((old) => old.slice(0, index + 1))
    setProp(null)
  }
  const current = r.types.find((x) => x.name === path.at(-1)) || r.types[0]
  const left = r.links.filter((l) => l.target === current.name && l.source !== current.name)
  const right = r.links.filter((l) => l.source === current.name)
  const graphHeight = Math.max(250, Math.max(left.length, right.length) * 68 + 20)
  const p = preview?.position
  const item = products.find((x) => x.productId === p?.productId)
  const records = {
    Facility: p,
    Position: p,
    Product: item,
    Batch: p,
    Advisory: notices[0],
    Lane: preview?.candidates?.[0],
    Shipment: p ? { shipmentId: p.shipmentId, to: p.facilityId, units: p.deliveryUnits } : null,
  }
  const record = records[current.name] || preview?.derived?.objects?.[current.name]?.[0]
  const field = prop || current.key.split('+')[0]
  const value = record?.[field]
  return (
    <section className="ontologyGraph">
      <header>
        <div>
          <h2>Object types</h2>
          <small>
            {r.types.length} types · {r.links.length} typed relationships
          </small>
        </div>
        <select aria-label="Browse object types" value={current.name} onChange={(e) => pick(e.target.value)}>
          {r.types.map((t) => (
            <option key={t.name}>{t.name}</option>
          ))}
        </select>
      </header>
      <div className="graphTrail">
        <button
          aria-label="Previous object type"
          disabled={path.length === 1}
          onClick={() => back(path.length - 2)}
        >
          <ArrowLeft size={15} />
        </button>
        <GitFork size={14} />
        {path.map((name, i) => (
          <button key={i} disabled={i === path.length - 1} onClick={() => back(i)}>
            {i > 0 && <ChevronRight size={12} />}
            {name}
          </button>
        ))}
      </div>
      <div className="graphStage" style={{ '--graphHeight': graphHeight + 'px' }}>
        <Arm rows={left} side="incoming" onSelect={pick} graphHeight={graphHeight} />
        <div className="typeTile focalType">
          <Symbol name={current.name} />
          <strong>{current.name}</strong>
          <small>{current.interface || 'Custom object'}</small>
        </div>
        <Arm rows={right} side="outgoing" onSelect={pick} graphHeight={graphHeight} />
      </div>
      <div className="graphProps">
        <div className="graphInfo">
          <span>
            <Database size={15} />
            {current.name} properties
          </span>
          <span>
            <Link2 size={14} />
            {left.length + right.length} links
          </span>
          <button onClick={() => navigate('Explorer')}>
            Object explorer <ArrowUpRight size={13} />
          </button>
        </div>
        <div className="graphChips">
          {current.fields.map((f) => (
            <button key={f} aria-pressed={field === f} onClick={() => setProp(f)}>
              {current.key.split('+').includes(f) && <KeyRound size={12} />}
              {f}
            </button>
          ))}
        </div>
        <div className="graphValue">
          <code>
            {current.name}.{field}
          </code>
          <span>
            {value == null
              ? 'No value in the current selection'
              : typeof value === 'object'
                ? JSON.stringify(value)
                : String(value)}
          </span>
        </div>
      </div>
    </section>
  )
}
