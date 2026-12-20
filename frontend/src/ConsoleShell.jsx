import { useEffect, useRef, useState } from 'react'
import {
  Map,
  Building2,
  Split,
  ClipboardCheck,
  Snowflake,
  ChartNoAxesCombined,
  Sparkles,
  Boxes,
  GitFork,
  PanelsTopLeft,
  ShieldCheck,
  Search,
  ChevronRight,
  ChevronDown,
  LogOut,
  PanelLeft,
  RefreshCw,
  X,
  MapPin,
  MapPinned,
  Hospital,
  Pill,
  SlidersHorizontal,
  PanelRight,
  CircleUserRound,
  Waypoints,
  CornerDownLeft,
} from 'lucide-react'
import { changeRole, signOut, stamp } from './client'
import '@fontsource-variable/inter'

const pages = [
  ['Network', Map, 'Network', 'Supply network'],
  ['Allocation', Split, 'Allocation', 'District allocation'],
  ['Decisions', ClipboardCheck, 'Decisions', 'Decision queue'],
  ['Cold chain', Snowflake, 'Cold chain', 'Cold chain'],
  ['Forecast lab', ChartNoAxesCombined, 'Forecast', 'Forecast lab'],
  ['Planner', Sparkles, 'Agent', 'Operations agent'],
  ['Explorer', Boxes, 'Explorer', 'Object explorer'],
  ['Lineage', GitFork, 'Lineage', 'Data lineage'],
  ['Ontology', Waypoints, 'Ontology', 'Ontology'],
  ['Workshop', PanelsTopLeft, 'Workshop', 'Workshop'],
  ['Governance', ShieldCheck, 'Governance', 'Governance'],
]
export const pageNames = [...pages.map(([name]) => name), 'Inventory']
export const pageTitle = (page) =>
  page === 'Inventory' ? 'Supply network' : pages.find(([name]) => page === name)?.[3]
const matches = (a, b) => a === b || (a === 'Network' && b === 'Inventory')
const hasScope = (identity) => Boolean(identity.stateCode || identity.districtCode)

function Orbit() {
  return (
    <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden>
      <circle cx="16" cy="16" r="11" stroke="currentColor" strokeWidth="2.2" />
      <ellipse
        cx="16"
        cy="16"
        rx="15"
        ry="5.1"
        transform="rotate(-33 16 16)"
        stroke="#93c5ff"
        strokeWidth="1.45"
      />
      <circle cx="26" cy="7" r="2.6" fill="#63a9ff" stroke="#162337" />
    </svg>
  )
}

function Jump({ session, onExit, navigate, change, sites, districts, products }) {
  const [term, setTerm] = useState('')
  const [cursor, setCursor] = useState(0)
  const dialog = useRef(null)
  const list = useRef(null)
  useEffect(() => {
    const node = dialog.current
    node.showModal()
    return () => node.close()
  }, [])
  useEffect(() => {
    list.current?.children[cursor]?.scrollIntoView({ block: 'nearest' })
  }, [cursor, term])
  const resources = [
    ['state', MapPin, 'State or UT', 'stateCode', session.states],
    ['district', MapPinned, 'District', 'districtCode', districts],
    ['facility', Hospital, 'Facility', 'facilityId', sites],
    ['product', Pill, 'Product', 'productId', products],
  ]
  const entries = [
    ...pages
      .filter(([id]) => id !== 'Cold chain' || !hasScope(session.person))
      .map(([id, Icon, , title]) => ({ Icon, title, detail: 'View', id, open: () => navigate(id) })),
    ...resources.flatMap(([k, Icon, detail, key, rows]) =>
      rows.map((row) => ({
        Icon,
        detail,
        title: row.label || row.name,
        id: row[key],
        open: () => {
          change(k, row[key])
          navigate('Network')
        },
      })),
    ),
  ].filter(({ title, detail, id }) =>
    (title + ' ' + id + ' ' + detail).toLowerCase().includes(term.trim().toLowerCase()),
  )
  const go = (entry) => {
    if (entry) {
      entry.open()
      onExit()
    }
  }
  return (
    <dialog
      ref={dialog}
      className="jumpDialog"
      aria-label="Search workspace"
      onCancel={onExit}
      onClick={(e) => {
        if (e.target === dialog.current) onExit()
      }}
      onKeyDown={(e) => {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault()
          setCursor(
            (cursor + (e.key === 'ArrowDown' ? 1 : -1) + entries.length) % Math.max(1, entries.length),
          )
        } else if (e.key === 'Enter' && e.target.tagName === 'INPUT') {
          e.preventDefault()
          go(entries[cursor])
        }
      }}
    >
      <div className="jumpHeader">
        <Search size={18} />
        <input
          autoFocus
          aria-label="Find a view or object"
          placeholder="Search views, states and objects in scope"
          value={term}
          onChange={(e) => {
            setTerm(e.target.value)
            setCursor(0)
          }}
        />
        <button className="plainBtn" aria-label="Close search" onClick={onExit}>
          <X size={17} />
        </button>
      </div>
      <div className="jumpList" ref={list}>
        {entries.map(({ Icon, title, detail, id }, i) => (
          <button
            type="button"
            key={detail + id}
            className={i === cursor ? 'selected' : ''}
            onClick={() => go(entries[i])}
          >
            <Icon size={17} />
            <span>{title}</span>
            <small>{detail}</small>
            {i === cursor && <CornerDownLeft size={14} />}
          </button>
        ))}
        {!entries.length && <div className="blank">No matches in this selection.</div>}
      </div>
      <footer>↑ ↓ &nbsp; Move &emsp; Enter &nbsp; Open &emsp; Esc &nbsp; Close</footer>
    </dialog>
  )
}

export function Navigation({
  page,
  session,
  navigate,
  agentOpen,
  toggleAgent,
  refresh,
  change,
  sites,
  districts,
  products,
  queued,
}) {
  const [menu, setMenu] = useState('')
  const identity = session.person
  const close = () => setMenu('')
  useEffect(() => {
    const key = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setMenu((v) => (v === 'find' ? '' : 'find'))
      } else if (e.key === 'Escape') close()
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [])
  const pick = (id) => {
    close()
    navigate(id)
  }
  const toggle = (id) => setMenu((current) => (current === id ? '' : id))
  return (
    <>
      {['nav', 'profile'].includes(menu) && (
        <button className="uiScrim" aria-label="Close menu" onClick={close} />
      )}
      <aside className={'appRail ' + (menu === 'nav' ? 'railOpen' : '')} aria-label="Workspace views">
        <button
          className="homeMark"
          onClick={() => pick('Network')}
          title="Continuum home"
          aria-label="Continuum home"
        >
          <Orbit />
        </button>
        <nav>
          {pages.map(([id, Icon, caption, title], i) =>
            id === 'Cold chain' && hasScope(identity) ? null : (
              <div key={id} className={i === 4 || i === 8 ? 'railBreak' : ''}>
                <button
                  onClick={() => pick(id)}
                  aria-label={id}
                  title={title}
                  aria-current={matches(id, page) ? 'page' : undefined}
                >
                  <Icon size={19} strokeWidth={1.7} />
                  <span>{caption}</span>
                </button>
              </div>
            ),
          )}
        </nav>
        <div className="profileSlot">
          <button
            title="Account and role"
            aria-label="Account and role"
            onClick={() => toggle('profile')}
            aria-expanded={menu === 'profile'}
          >
            <CircleUserRound size={23} strokeWidth={1.6} />
          </button>
        </div>
      </aside>
      <header className="commandBar">
        <button className="plainBtn mobileNav" aria-label="Workspace menu" onClick={() => toggle('nav')}>
          <PanelLeft size={19} />
        </button>
        <div className="brandText">Continuum</div>
        <span className="headerCrumb">
          <ChevronRight size={14} />
          <span className="flagIn" aria-hidden="true" />
          India
        </span>
        <span className="headerCrumb">
          <ChevronRight size={14} />
          {page === 'Planner' ? 'Agent' : page === 'Inventory' ? 'Inventory' : page}
        </span>
        <button className="searchLaunch" aria-label="Search workspace" onClick={() => setMenu('find')}>
          <Search size={15} />
          <span>Search workspace</span>
          <kbd>Ctrl K</kbd>
        </button>
        <div className="commandRight">
          <span className="simStatus" title={'Simulation as of ' + stamp(session.asOf) + ' IST'}>
            <i />
            Simulation
          </span>
          <button
            className="plainBtn refreshBtn"
            onClick={refresh}
            aria-label="Refresh data"
            title="Refresh data"
          >
            <RefreshCw size={16} className={queued ? 'spinMark' : ''} />
          </button>
          <button
            className="agentToggle"
            aria-pressed={agentOpen || page === 'Planner'}
            onClick={toggleAgent}
            aria-label="Toggle operations agent"
          >
            <Sparkles size={15} strokeWidth={2} />
            <span>Agent</span>
            <PanelRight size={14} />
          </button>
          <button
            className="userTag"
            aria-label={'Account · ' + identity.role}
            title={identity.role}
            onClick={() => toggle('profile')}
          >
            {identity.role.slice(0, 2).toUpperCase()}
          </button>
        </div>
      </header>
      {menu === 'profile' && (
        <section className="accountMenu">
          <strong>{identity.role}</strong>
          <small>
            {identity.districtCode
              ? 'District ' + identity.districtCode
              : identity.stateCode
                ? 'State ' + identity.stateCode
                : 'National'}{' '}
            access · {identity.local ? 'Local preview' : 'AWS pilot'}
          </small>
          {identity.local ? (
            <label>
              Local role
              <select value={identity.role} onChange={(e) => changeRole(e.target.value)}>
                {session.roles.map((role) => (
                  <option key={role}>{role}</option>
                ))}
              </select>
            </label>
          ) : (
            <button type="button" className="plainBtn" onClick={signOut}>
              <LogOut size={15} />
              Sign out
            </button>
          )}
        </section>
      )}
      {menu === 'find' && (
        <Jump {...{ session, navigate, change, sites, districts, products }} onExit={close} />
      )}
    </>
  )
}

export function ObjectBar({ area, states, districts, sites, products, change, busy }) {
  const config = [
    ['state', states, 'State or UT', 'stateCode', MapPin],
    ['district', districts, 'District', 'districtCode', MapPinned],
    ['facility', sites, 'Facility', 'facilityId', Hospital],
    ['product', products, 'Product', 'productId', Pill],
  ]
  return (
    <section className="picks" aria-label="Selected objects">
      {config.map(([key, options, title, id, Icon]) => {
        const item = options.find((x) => x[id] === area[key])
        const label = item?.label || item?.name
        return (
          <label key={key} title={title + ' · ' + (label || 'Loading')}>
            <Icon size={15} />
            <span>{label || 'Loading…'}</span>
            <ChevronDown size={14} />
            <select
              aria-label={title}
              value={area[key]}
              disabled={busy || !options.length}
              onChange={(e) => change(key, e.target.value)}
            >
              {options.map((x) => (
                <option key={x[id]} value={x[id]}>
                  {x.label || x.name}
                </option>
              ))}
            </select>
          </label>
        )
      })}
    </section>
  )
}

export function NetworkHeading({ page, navigate, counts, session, scenarioOpen, setScenarioOpen, params }) {
  const scoped = hasScope(session.person)
  return (
    <div className="networkHeading">
      <div>
        <h1>Supply network</h1>
        <div className="networkCounts">
          {scoped ? (
            'Assigned area'
          ) : (
            <>
              {counts.jurisdictions} states &amp; UTs <i />
              {counts.districts} districts <i />
              {counts.facilities.toLocaleString('en-IN')} facilities
            </>
          )}
        </div>
      </div>
      <div className="viewGroup">
        <div className="switcher">
          <button onClick={() => navigate('Network')} aria-pressed={page === 'Network'}>
            <Map size={14} />
            Map
          </button>
          <button onClick={() => navigate('Inventory')} aria-pressed={page === 'Inventory'}>
            <Building2 size={14} />
            Inventory
          </button>
        </div>
        <button
          type="button"
          className="scenarioTrigger"
          aria-expanded={scenarioOpen}
          onClick={() => setScenarioOpen(!scenarioOpen)}
        >
          <SlidersHorizontal size={14} />
          Scenario
          {params.delay > 0 && <b>+{params.delay}d</b>}
          <ChevronDown size={13} />
        </button>
      </div>
    </div>
  )
}
