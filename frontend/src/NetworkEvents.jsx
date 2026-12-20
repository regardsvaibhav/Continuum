import { useState } from 'react'
import {
  ChevronDown,
  ChevronUp,
  ChevronRight,
  CloudLightning,
  Snowflake,
  Waves,
  Factory,
  Ship,
  Thermometer,
  FileClock,
  CircleAlert,
  MoveUpRight,
  Truck,
  PackageOpen,
  RadioTower,
  Route,
} from 'lucide-react'
import { fmt, stamp } from './client'
import { Sources } from './Widgets'

const incidents = {
  'odisha-cyclone': [CloudLightning, 'Weather'],
  'snow-07': [Snowflake, 'Weather'],
  'assam-flood': [Waves, 'Transport'],
  'western-interruption': [Factory, 'Supplier'],
  'island-resupply': [Ship, 'Transport'],
  'heat-telemetry': [Thermometer, 'Cold chain'],
  'notice-correction': [FileClock, 'Advisory'],
}
export default function NetworkEvents({
  session,
  a,
  chooseScenario,
  changeLane,
  navigate,
  busy,
  expanded,
  setExpanded,
  highlight: selected,
  setHighlight: setSelected,
}) {
  const [active, setActive] = useState('Disruptions')
  const scenarios = session.scenarios.filter(
    (s) =>
      s.stateCodes.some((code) => session.states.some((x) => x.stateCode === code)) &&
      (!session.person.districtCode ||
        s.targetIds.some(
          (id) =>
            id === 'STORE-' + session.person.districtCode ||
            id.startsWith('FAC-' + session.person.districtCode + '-'),
        )),
  )
  const shipment = a?.position
  const lanes = a?.candidates
  return (
    <section className="eventDock" aria-label="Network activity">
      <header>
        {[
          [RadioTower, 'Disruptions', scenarios.length],
          [Route, 'Supply lanes', lanes?.length],
          [Truck, 'Inbound', shipment ? 1 + Object.keys(shipment.incoming).length : 0],
        ].map(([Icon, name, count]) => (
          <button
            key={name}
            aria-pressed={active === name}
            onClick={() => {
              setActive(name)
              setSelected(null)
            }}
          >
            <Icon size={15} />
            {name}
            <b>{count ?? '–'}</b>
          </button>
        ))}
        <small className="eventTime">{stamp(session.asOf)} IST</small>
        <button
          className="plainBtn eventExpand"
          aria-label={expanded ? 'Restore map' : 'Expand activity'}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? <ChevronDown size={16} /> : <ChevronUp size={16} />}
        </button>
      </header>
      <div className="eventsBody" key={active}>
        {active === 'Disruptions' && (
          <>
            {scenarios.map((s) => {
              const [Icon, kind] = incidents[s.scenarioId] || [CircleAlert, 'Event']
              const regions = s.stateCodes
                .map((sc) => session.states.find((t) => t.stateCode === sc)?.name)
                .filter(Boolean)
              const open = selected === s.scenarioId
              const target = s.targetIds.find((t) => t.startsWith('FAC-'))
              return (
                <div key={s.scenarioId} className="incident">
                  <button
                    type="button"
                    aria-expanded={open}
                    className="incidentRow"
                    onClick={() => setSelected(open ? null : s.scenarioId)}
                  >
                    <span className="eventTitle">
                      <Icon size={16} />
                      {s.title}
                    </span>
                    <span className="eventKind">{kind}</span>
                    <span className="eventRegion" title={regions.join(', ')}>
                      {regions.join(', ')}
                    </span>
                    <span className="openEvent">
                      <i />
                      {s.status.toLowerCase()}
                    </span>
                    <ChevronRight size={15} />
                  </button>
                  {open && (
                    <div className="incidentDetail">
                      <p>{s.summary}</p>
                      <button className="act quiet" disabled={busy} onClick={() => chooseScenario(s, target)}>
                        {target ? 'View affected facility' : 'View affected hub'}
                        <MoveUpRight size={13} />
                      </button>
                    </div>
                  )}
                </div>
              )
            })}
            {!scenarios.length && <div className="blank">No disruptions linked to your area.</div>}
          </>
        )}
        {active === 'Supply lanes' && a && <Sources a={a} change={changeLane} />}
        {active === 'Inbound' && shipment && (
          <div className="inbound">
            <div className="inboundRow">
              <PackageOpen size={18} />
              <div>
                <b>{shipment.name}</b>
                <small>{shipment.shipmentId}</small>
              </div>
              <strong>{fmt(shipment.deliveryUnits)} units</strong>
              <span>{a.days} days in scenario</span>
              <button type="button" className="act quiet" onClick={() => navigate('Explorer')}>
                Trace route
              </button>
            </div>
            {Object.entries(shipment.incoming).map(([ref, line]) => (
              <div key={ref} className="inboundRow">
                <Truck size={18} />
                <span>{ref}</span>
                <b>{fmt(line.units)} units</b>
                <span>Day {fmt(line.arrival)}</span>
              </div>
            ))}
          </div>
        )}
        {active !== 'Disruptions' && !a && <div className="blank">Loading facility…</div>}
      </div>
    </section>
  )
}
