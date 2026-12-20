import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowRight, Check, Layers, Minus, Pause, Play, Plus, Scan, X } from 'lucide-react'
import geography from './atlas/basemap.json'
import terrain from './atlas/relief.png'
import './atlas.css'

// The synthetic network specifies eight regional depots in this ring order, but
// no depot coordinates. These city anchors locate the depots for display only.
const DEPOTS = [
  ['north', 'New Delhi', 28.61, 77.21],
  ['west', 'Mumbai', 19.08, 72.88],
  ['central', 'Bhopal', 23.26, 77.41],
  ['plains', 'Varanasi', 25.32, 82.97],
  ['east', 'Kolkata', 22.57, 88.36],
  ['northeast', 'Guwahati', 26.14, 91.74],
  ['deccan', 'Hyderabad', 17.39, 78.49],
  ['south', 'Chennai', 13.08, 80.27],
].map(([region, name, lat, lon]) => ({ id: 'DEPOT-' + region, region, name, lat, lon, kind: 'depot' }))

const MAP_LABELS = [
  [29.7, 68.3, 'PAKISTAN'],
  [33.3, 94, 'CHINA'],
  [21.9, 97.2, 'MYANMAR'],
  [28.8, 83.5, 'NEPAL'],
  [24.2, 90, 'BANGLADESH'],
  [27.5, 90.45, 'BHUTAN'],
  [7.1, 80.9, 'SRI LANKA'],
  [33.9, 64.8, 'AFGHANISTAN'],
  [15.3, 66.8, 'Arabian Sea', true],
  [14.9, 87.3, 'Bay of Bengal', true],
  [9, 97, 'Andaman Sea', true],
  [3.2, 77, 'Indian Ocean', true],
]
const LEVELS = ['India', 'Districts', 'Facilities']
const HOME = { x: 0, y: 0, zoom: 1 }
const clamp = (n, a, b) => Math.min(b, Math.max(a, n))
const format = (v) => Number(v).toLocaleString('en-IN')
const compactName = (s) =>
  s.stateCode === '38' ? 'DNH & DD' : s.stateCode === '35' ? 'Andaman & Nicobar' : s.name
// Web Mercator in the same local integer coordinate system as the prebuilt vector paths.
function project({ lat, lon }) {
  return { x: (lon - 60) * 256, y: (-Math.asinh(Math.tan((lat * Math.PI) / 180)) * 180 * 256) / Math.PI }
}

function fit(points, level, width, height) {
  const rows =
    level && points.length
      ? points.map(project)
      : [project({ lat: 37.1, lon: 68.1 }), project({ lat: 6.7, lon: 97.45 })]
  const xs = rows.map((p) => p.x),
    ys = rows.map((p) => p.y)
  const [left, right, top, bottom] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const mobile = width < 540
  const insetX = level ? (mobile ? 100 : 210) : mobile ? 40 : 90
  const insetY = level ? Math.min(175, height * 0.4) : mobile ? 102 : height < 300 ? 32 : 38
  const minSpan = level === 2 ? 4 : 95
  return {
    cx: (left + right) / 2,
    cy: (top + bottom) / 2,
    k: Math.max(
      0.001,
      Math.min(
        (width - insetX) / Math.max(minSpan, right - left),
        (height - insetY) / Math.max(minSpan, bottom - top),
      ),
    ),
  }
}

// Lanes follow the pilot's directed topology. Moving marks encode direction,
// not GPS observations or dispatch events. Only confirmed preview sources appear locally.
function graph(level, states, districts, sites, state, district, facility, preview) {
  const active = states.find((s) => s.stateCode === state)
  const hub = (p) => ({ ...p, id: p.hubId, label: compactName(p), kind: 'hub' })
  const store = (p) => ({ ...p, id: p.storeId, kind: 'store' })
  const regional = DEPOTS.filter((p) => states.some((s) => s.region === p.region))
  if (!level) {
    const nodes = states.map(hub)
    const lines = regional.flatMap((p) => {
      const next = DEPOTS[(DEPOTS.indexOf(p) + 1) % DEPOTS.length]
      return regional.includes(next) ? [{ a: p, b: next, main: true }] : []
    })
    for (const s of nodes) {
      const depot = regional.find((d) => d.region === s.region)
      if (depot)
        lines.push({
          a: depot,
          b: s,
          marine: ['31', '35'].includes(s.stateCode),
          selected: s.stateCode === state,
        })
    }
    return { nodes: [...nodes, ...regional], lines, selected: active?.hubId }
  }
  if (level === 1 && active) {
    const source = hub(active)
    const stores = districts.map(store)
    return {
      nodes: [source, ...stores],
      lines: stores.map((d) => ({ a: source, b: d, selected: d.districtCode === district })),
      selected: 'STORE-' + district,
    }
  }
  const nodes = sites.map((p) => ({
    ...p,
    id: p.facilityId,
    kind: 'site',
    label: p.name.split(' · ').at(-1),
  }))
  const position = districts.find((d) => d.districtCode === district)
  if (position) nodes.push(store(position))
  const dest = nodes.find((n) => n.id === facility)
  const lines = []
  for (const row of preview?.candidates || []) {
    const source = nodes.find((p) => p.id === row.facilityId)
    if (dest && source)
      lines.push({ a: source, b: dest, selected: !!row.proposed, closed: row.reason === 'Closed', row })
  }
  return { nodes, lines, selected: facility }
}

function linkPath(a, b, main) {
  const dx = b.x - a.x,
    dy = b.y - a.y
  const bend = main ? 0.18 : 0.105
  return (
    'M' +
    a.x +
    ',' +
    a.y +
    ' Q' +
    ((a.x + b.x) / 2 + dy * bend) +
    ',' +
    ((a.y + b.y) / 2 - dx * bend) +
    ' ' +
    b.x +
    ',' +
    b.y
  )
}

function Lane({ line, coords, index, moving, highlighted, focused }) {
  const { a, b, selected, main, marine, closed } = line
  const { x, y } = coords(a)
  const end = coords(b)
  const dist = Math.hypot(end.x - x, end.y - y)
  if (dist < 1) return null
  const d = linkPath({ x, y }, end, main)
  const tone = closed ? 'closed' : selected || focused ? 'chosen' : main ? 'primary' : ''
  const duration = clamp(dist / 29, 2.2, 13)
  return (
    <g className={'atlas-lane ' + tone + (highlighted ? ' lit' : '')}>
      <path d={d} className="atlas-casing" />
      <path d={d} className="atlas-line" strokeDasharray={marine || closed ? '5 3' : undefined} />
      {!closed && moving && dist > 17 && (
        <g className="atlas-parcel">
          <animateMotion
            path={d}
            rotate="auto"
            repeatCount="indefinite"
            dur={duration + 's'}
            begin={-(index * 0.52) + 's'}
          />
          {(main || selected) && (
            <path d="M-9 0H0" stroke="currentColor" strokeWidth="3" opacity=".36" strokeLinecap="round" />
          )}
          <circle r={selected || main ? 3.35 : 2.45} />
        </g>
      )}
    </g>
  )
}

function labelPositions(nodes, selected, coords, level, w, h, zoom) {
  const compact = w < 540 || h < 420
  const result = new Map()
  const priority = (n) =>
    n.id === selected ? 0 : n.kind === 'depot' || level === 2 ? 1 : n.kind === 'hub' ? 2 : 3
  const order = nodes.slice().sort((a, b) => priority(a) - priority(b) || b.facilities - a.facilities)
  const boxes = nodes.map((p) => {
    const { x, y } = coords(p)
    return [x - 7, y - 7, x + 7, y + 7]
  })
  const limit = level === 2 ? nodes.length : Math.round((h < 300 ? 5 : compact ? 9 : 14) * zoom)
  for (const n of order) {
    if (result.size >= limit) break
    const { x, y } = coords(n)
    if (x < 0 || x > w || y < 0 || y > h) continue
    const text = n.label || n.name
    const width = text.length * (priority(n) <= 1 ? 6.5 : 6) + 6
    const left = x < w / 2
    const offset = n.id === selected ? 14 : 11
    const places = [
      [1, 0],
      [-1, 0],
      [0, -1],
      [0, 1],
      [1, 1],
      [-1, -1],
      [1, -1],
      [-1, 1],
    ]
    for (const [direction, dy] of places) {
      const side = direction * (left ? -1 : 1)
      const px = x + offset * side,
        py = y + dy * 15
      const a = px - (side === 0 ? width / 2 : side === 1 ? 0 : width)
      if (a < 7 || a + width > w - 7 || py < 13 || py + 13 > h) continue
      if (py < 55 && (a < 220 || a + width > w - 90)) continue
      if (py > h - 58 && (a < (w <= 1020 ? 135 : 310) || a + width > w - 55)) continue
      if (
        n.id !== selected &&
        boxes.some(([l, t, r, b]) => a <= r && a + width >= l && py + 8 >= t && py - 8 <= b)
      )
        continue
      result.set(n.id, { x: px, y: py, textAnchor: side === 0 ? 'middle' : side === 1 ? 'start' : 'end' })
      boxes.push([a, py - 9, a + width, py + 9])
      break
    }
  }
  return result
}

function BaseMap({
  level,
  active,
  hover,
  states,
  onSelect,
  transform,
  relief,
  coords,
  zoom,
  labels,
  width,
  height,
}) {
  const show = level < 2
  return (
    <>
      {show && (
        <g transform={transform} className="atlas-land">
          <path d={geography.region} className="atlas-region" />
          <path d={geography.border} className="atlas-country" />
          {Object.entries(geography.states).map(([code, d]) => {
            const state = states.find((s) => s.stateCode === code)
            return (
              <path
                key={code}
                d={d}
                className={
                  'atlas-state' +
                  (active === code ? ' selected' : hover === state?.hubId && state ? ' over' : '')
                }
                style={!level && state ? { cursor: 'pointer' } : undefined}
                onClick={(e) => !level && state && onSelect(e, state.hubId)}
              />
            )
          })}
          <path d={geography.rivers} className="atlas-rivers" />
          {relief && (
            <image
              href={terrain}
              x={-20 * 256}
              y={-52 * 256}
              width={85 * 256}
              height={56 * 256}
              preserveAspectRatio="none"
              opacity=".16"
              pointerEvents="none"
            />
          )}
          <path d={geography.border} className="atlas-border" />
        </g>
      )}
      {show &&
        labels &&
        MAP_LABELS.map(([lat, lon, text, sea]) => {
          const { x, y } = coords({ lat, lon })
          const margin = text.length * 4.5
          if (
            x < margin ||
            x > width - margin ||
            y < 12 ||
            y > height - 8 ||
            (y < 64 && (x < 225 + margin || x > width - 100 - margin)) ||
            (y > height - 125 && x > width - 54 - margin) ||
            (y > height - 86 && x < 150 + margin)
          )
            return null
          const small = ['BHUTAN', 'BANGLADESH', 'SRI LANKA'].includes(text)
          if (small && !level && zoom < 1.7) return null
          return (
            <text key={text} x={x} y={y} textAnchor="middle" className={sea ? 'atlas-sea' : 'atlas-neighbor'}>
              {text}
            </text>
          )
        })}
    </>
  )
}

function Mark({ node, active, hover, coords, onSelect, setHover, alerts }) {
  const { x, y } = coords(node)
  const depot = node.kind === 'depot' || node.kind === 'store'
  return (
    <g
      transform={'translate(' + x + ' ' + y + ')'}
      className={'atlas-point ' + node.kind + (active ? ' active' : '') + (hover ? ' over' : '')}
      role="button"
      aria-label={node.name + ' ' + node.kind}
      aria-description={alerts?.join(', ')}
      aria-pressed={active}
      tabIndex={0}
      onMouseEnter={() => setHover(node.id)}
      onMouseLeave={() => setHover(null)}
      onFocus={() => setHover(node.id)}
      onBlur={() => setHover(null)}
      onClick={(e) => onSelect(e, node.id)}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onSelect(e, node.id)
        }
      }}
    >
      <circle className="atlas-hit" r="10" fill="transparent" />
      {!!alerts && <circle className="atlas-alert" r={active ? 13 : 9} />}
      <circle className="atlas-halo" r="10" />
      {depot ? (
        <rect x="-5" y="-5" width="10" height="10" rx="1.5" transform="rotate(45)" className="atlas-pin" />
      ) : (
        <circle r={active ? 6 : node.kind === 'site' ? 5.5 : 4.4} className="atlas-pin" />
      )}
      {(depot || active) && <circle r="1.9" fill="white" />}
    </g>
  )
}

function Summary({ node, data, sites, preview, onInspect, onDrill, close, alerts, level }) {
  const isSite = node.kind === 'site'
  const rows = data.lines.filter((l) => l.a.id === node.id)
  const row = rows[0]?.row
  const current = sites.find((s) => s.facilityId === preview?.position?.facilityId)
  const next =
    !level && node.kind === 'hub'
      ? 'View districts'
      : level === 1 && node.kind === 'store'
        ? 'View facilities'
        : null
  return (
    <div className="atlas-summary atlas-surface">
      <div className="atlas-code">{node.id}</div>
      <button type="button" className="atlas-close" aria-label="Close map details" onClick={close}>
        <X size={15} />
      </button>
      <strong>{node.name}</strong>
      <div className="atlas-detail">
        {node.kind === 'depot' && (
          <>
            {node.region} depot · {rows.filter((l) => !l.main).length} hub links
          </>
        )}
        {node.kind === 'hub' && (
          <>
            {node.districts} districts · {format(node.facilities)} service sites
          </>
        )}
        {node.kind === 'store' && !row && <>{node.facilities} service sites</>}
        {row && (
          <>
            {row.mode} · {row.minutes} min · {row.reason}
            <br />
            {format(row.proposed)} units proposed
          </>
        )}
        {isSite && current?.facilityId === node.id && (
          <>
            {preview.position.productId} · {format(preview.position.available)} available
          </>
        )}
      </div>
      {alerts?.map((title) => (
        <div className="atlas-incident" key={title}>
          {title}
        </div>
      ))}
      {next ? (
        <button type="button" className="atlas-jump" onClick={onDrill}>
          {next}
          <ArrowRight size={13} />
        </button>
      ) : (
        isSite &&
        onInspect && (
          <button type="button" className="atlas-jump" onClick={onInspect}>
            Inspect facility
            <ArrowRight size={13} />
          </button>
        )
      )}
    </div>
  )
}

export default function NetworkAtlas({
  states = [],
  districts = [],
  sites = [],
  state,
  district,
  facility,
  product,
  preview,
  choose,
  onInspect,
  scenarios = [],
  highlight = null,
}) {
  const frame = useRef(null),
    drag = useRef(null)
  const [size, setSize] = useState({ width: 900, height: 540 })
  const [level, setLevel] = useState(() => (states.length === 1 ? 1 : 0))
  const [open, setOpen] = useState(false)
  const [layers, setLayers] = useState({ Routes: true, Labels: true, Disruptions: false, Relief: true })
  const [motion, setMotion] = useState(() => !window.matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [hover, setHover] = useState(null)
  const [detail, setDetail] = useState(null)
  const [view, setView] = useState(HOME)
  const { width, height } = size
  const scoped = districts.filter((d) => d.stateCode === state)
  const local = sites.filter((s) => s.stateCode === state && s.districtCode === district)
  const current =
    preview?.position?.facilityId === facility && preview?.position?.productId === product ? preview : null
  const data = graph(level, states, scoped, local, state, district, facility, current)
  const alerts = new Map()
  const visible = scenarios.filter((s) => (highlight ? s.scenarioId === highlight : layers.Disruptions))
  for (const node of data.nodes) {
    const matched = visible.filter(
      (s) => s.targetIds.includes(node.id) || (node.kind === 'hub' && s.stateCodes.includes(node.stateCode)),
    )
    if (matched.length)
      alerts.set(
        node.id,
        matched.map((s) => s.title),
      )
  }
  const active = data.nodes.find((n) => n.id === detail)
  const inspect = data.nodes.find((n) => n.id === hover)
  const { cx, cy, k } = fit(data.nodes, level, width, height)
  const scale = k * view.zoom
  const ox = width / 2 + view.x - cx * scale
  const oy = height / 2 + view.y - cy * scale
  const transform = 'translate(' + ox + ' ' + oy + ') scale(' + scale + ')'
  function coords(point) {
    const p = project(point)
    return { x: ox + p.x * scale, y: oy + p.y * scale }
  }
  const labelMap = labelPositions(data.nodes, data.selected, coords, level, width, height, view.zoom)
  const lat = Math.atan(Math.sinh((((height / 2 - oy) / scale / 256) * -Math.PI) / 180))
  const kmPerPx = (111.32 * Math.cos(lat)) / scale / 256
  const km =
    [1000, 500, 200, 100, 50, 20, 10, 5, 2, 1, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01].find(
      (v) => v < kmPerPx * 84,
    ) || 0.01

  useLayoutEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect
      if (width && height) setSize({ width, height })
    })
    observer.observe(frame.current)
    return () => observer.disconnect()
  }, [])
  useEffect(() => {
    setView(HOME)
    setHover(null)
  }, [level, level ? state : null, level === 2 ? district : null])
  useEffect(() => {
    if (highlight) {
      setLevel(0)
      setOpen(false)
      setView(HOME)
      setDetail(null)
    }
  }, [highlight])

  function constrain(x, y, zoom) {
    const bound = (extent) => extent * (0.12 + (zoom - 1) / 2)
    return { x: clamp(x, -bound(width), bound(width)), y: clamp(y, -bound(height), bound(height)), zoom }
  }
  function zoomBy(amount, x = 0, y = 0) {
    setView((v) => {
      const zoom = clamp(v.zoom * amount, 1, 12)
      return constrain(x + ((v.x - x) * zoom) / v.zoom, y + ((v.y - y) * zoom) / v.zoom, zoom)
    })
  }
  function pointerDown(e) {
    if (e.button !== 0) return
    drag.current = { x: e.clientX, y: e.clientY, view, moved: false }
  }
  function pointerMove(e) {
    if (!drag.current || !(e.buttons & 1)) return
    const { x, y, view: start } = drag.current
    const dx = e.clientX - x,
      dy = e.clientY - y
    if (!drag.current.moved && Math.hypot(dx, dy) > 4) {
      e.currentTarget.setPointerCapture(e.pointerId)
      drag.current.moved = true
      setHover(null)
    }
    if (drag.current.moved) setView(constrain(start.x + dx, start.y + dy, start.zoom))
  }
  function keyboard(e) {
    if (e.key === 'Escape') {
      setDetail(null)
      setOpen(false)
    } else if (e.key === '+' || e.key === '=') zoomBy(1.5)
    else if (e.key === '-') zoomBy(1 / 1.5)
    else if (e.key === 'Home') setView(HOME)
    else if (e.key.startsWith('Arrow')) {
      e.preventDefault()
      const dx = e.key === 'ArrowLeft' ? 40 : e.key === 'ArrowRight' ? -40 : 0
      const dy = e.key === 'ArrowUp' ? 40 : e.key === 'ArrowDown' ? -40 : 0
      setView(constrain(view.x + dx, view.y + dy, view.zoom))
    }
  }
  function changeLevel(n) {
    setOpen(false)
    setDetail(null)
    setLevel(n)
    setView(HOME)
  }
  function select(e, id) {
    e.stopPropagation()
    if (e.type === 'click' && e.detail && drag.current?.moved) return
    const node = data.nodes.find((n) => n.id === id)
    if (!node) return
    setDetail(id)
    setOpen(false)
    if (!level && node.kind === 'hub' && state !== node.stateCode) choose('state', node.stateCode)
    if (level === 1 && node.kind === 'store' && district !== node.districtCode)
      choose('district', node.districtCode)
    if (level === 2 && node.kind === 'site' && facility !== node.facilityId)
      choose('facility', node.facilityId)
  }
  const localView = level === 2
  return (
    <div className={'network-atlas' + (localView ? ' atlas-local' : '')} ref={frame} onKeyDown={keyboard}>
      <svg
        width="100%"
        height="100%"
        className="atlas-stage"
        role="group"
        tabIndex={0}
        aria-label={
          LEVELS[level] + ' supply map. Use arrow keys to pan, plus and minus to zoom, and Home to reset.'
        }
        onPointerDown={pointerDown}
        onPointerMove={pointerMove}
        onPointerCancel={() => {
          drag.current = null
        }}
        onClick={() => {
          if (!drag.current?.moved) {
            setOpen(false)
            setDetail(null)
          }
        }}
        onDoubleClick={(e) => {
          const rect = e.currentTarget.getBoundingClientRect()
          zoomBy(1.75, e.clientX - rect.left - width / 2, e.clientY - rect.top - height / 2)
        }}
      >
        <BaseMap
          {...{ level, states, hover, transform, coords, width, height }}
          active={state}
          onSelect={select}
          zoom={view.zoom}
          relief={layers.Relief}
          labels={layers.Labels}
        />
        <g className="atlas-grid" aria-hidden="true">
          {Array.from({ length: Math.ceil(width / 75) + 1 }, (_, i) => (
            <path key={'v' + i} d={'M' + (i * 75 + (ox % 75)) + ' 0v' + height} />
          ))}
          {Array.from({ length: Math.ceil(height / 75) + 1 }, (_, i) => (
            <path key={'h' + i} d={'M0 ' + (i * 75 + (oy % 75)) + 'h' + width} />
          ))}
        </g>
        {layers.Routes &&
          data.lines.map((line, index) => (
            <Lane
              key={line.a.id + '>' + line.b.id}
              {...{ line, coords, index }}
              moving={motion}
              focused={!!highlight && alerts.has(line.b.id)}
              highlighted={!!hover && [line.a.id, line.b.id].includes(hover)}
            />
          ))}
        {data.nodes
          .slice()
          .sort((a, b) => Number(a.id === data.selected) - Number(b.id === data.selected))
          .map((node) => (
            <Mark
              key={node.id}
              {...{ node, coords, setHover }}
              alerts={alerts.get(node.id)}
              active={node.id === data.selected}
              hover={node.id === hover}
              onSelect={select}
            />
          ))}
        {data.nodes.map((node) => {
          const isSelected = node.id === data.selected
          if (!labelMap.has(node.id) || (!layers.Labels && !isSelected)) return null
          return (
            <text
              key={node.id}
              className={'atlas-label ' + node.kind + (isSelected ? ' active' : '')}
              {...labelMap.get(node.id)}
              dominantBaseline="central"
            >
              {node.label || node.name}
            </text>
          )
        })}
      </svg>
      {inspect && !active && !open && (
        <div
          className="atlas-hover"
          style={{
            left: clamp(coords(inspect).x, 100, width - 100),
            top: clamp(coords(inspect).y - 15, alerts.has(inspect.id) ? 95 : 52, height - 20),
          }}
        >
          <b>{inspect.name}</b>
          {inspect.id}
          {alerts.get(inspect.id)?.map((title) => (
            <span key={title}>{title}</span>
          ))}
        </div>
      )}
      <div className="atlas-levels atlas-surface" role="group" aria-label="Map coverage">
        {LEVELS.map((l, i) => (
          <button
            key={l}
            type="button"
            aria-pressed={i === level}
            onClick={() => changeLevel(i)}
            disabled={(i === 1 && !scoped.length) || (i === 2 && !local.length)}
          >
            {l}
          </button>
        ))}
      </div>
      <div className="atlas-settings atlas-surface">
        <button
          type="button"
          title={motion ? 'Pause flow animation' : 'Play flow animation'}
          aria-label={motion ? 'Pause flow animation' : 'Play flow animation'}
          disabled={!layers.Routes}
          onClick={() => setMotion((m) => !m)}
        >
          {motion ? <Pause size={14} fill="currentColor" /> : <Play size={14} fill="currentColor" />}
        </button>
        <button
          type="button"
          title="Map layers"
          aria-label="Map layers"
          aria-expanded={open}
          onClick={() => {
            setDetail(null)
            setOpen(!open)
          }}
        >
          <Layers size={16} />
        </button>
      </div>
      {open && (
        <div className="atlas-layer-menu atlas-surface">
          {Object.keys(layers)
            .filter((key) => key !== 'Relief' || !localView)
            .map((key) => (
              <button
                type="button"
                key={key}
                role="switch"
                aria-checked={layers[key]}
                disabled={key === 'Disruptions' && !!highlight}
                onClick={() => setLayers({ ...layers, [key]: !layers[key] })}
              >
                {key}
                {layers[key] && <Check size={15} />}
              </button>
            ))}
          <div>Simulated lane directions. Locations and depot anchors are approximate.</div>
          <div>
            <a
              href="https://github.com/ramSeraph/indian_admin_boundaries/releases/tag/states"
              target="_blank"
              rel="noreferrer"
            >
              LGD / BharatMaps · DataMeet
            </a>
            {' · '}
            <a href="https://www.naturalearthdata.com/" target="_blank" rel="noreferrer">
              Natural Earth
            </a>
            {' · '}
            <a href="https://doi.org/10.1029/2019EA000658" target="_blank" rel="noreferrer">
              SRTM15+
            </a>
          </div>
        </div>
      )}
      <div className="atlas-zoom atlas-surface">
        <button
          type="button"
          disabled={view.zoom >= 12}
          aria-label="Zoom in"
          title="Zoom in"
          onClick={() => zoomBy(1.5)}
        >
          <Plus size={16} />
        </button>
        <button
          type="button"
          disabled={view.zoom <= 1}
          aria-label="Zoom out"
          title="Zoom out"
          onClick={() => zoomBy(1 / 1.5)}
        >
          <Minus size={16} />
        </button>
        <button type="button" aria-label="Fit map" title="Fit map" onClick={() => setView(HOME)}>
          <Scan size={16} />
        </button>
      </div>
      <div className="atlas-scale" style={{ width: Math.max(26, km / kmPerPx) }}>
        {km < 1 ? Math.round(km * 1000) + ' m' : km + ' km'}
      </div>
      <div className="atlas-legend atlas-surface">
        <span>
          <i className="atlas-diamond" />
          {!level ? 'Depot' : 'Store'}
        </span>
        <span>
          <i className="atlas-dot" />
          {localView ? 'Facility' : 'Hub'}
        </span>
        {alerts.size > 0 ? (
          <span>
            <i className="atlas-ring" />
            Disruption
          </span>
        ) : (
          <span>
            <i className="atlas-focus" />
            Selected
          </span>
        )}
        {layers.Routes && (
          <span>
            <i className="atlas-trace" />
            {localView ? 'Candidates' : 'Simulated flow'}
          </span>
        )}
      </div>
      {active && (
        <Summary
          node={active}
          data={data}
          sites={local}
          preview={current}
          onInspect={onInspect}
          alerts={alerts.get(active.id)}
          level={level}
          onDrill={() => changeLevel(active.kind === 'hub' ? 1 : 2)}
          close={() => setDetail(null)}
        />
      )}
    </div>
  )
}
