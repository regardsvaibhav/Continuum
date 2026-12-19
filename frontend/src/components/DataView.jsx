import { REASONS, fmt } from '../format'

// Shows a tool's JSON input or output as labelled values and tables. Values are formatted, never reinterpreted;
// the raw JSON stays available beside it.

const ACRONYMS = { id: 'ID', ids: 'IDs', eta: 'ETA', ari: 'ARI', nh44: 'NH-44' }

/** demandGapUnits / scenario_id -> "Demand gap units" / "Scenario ID". Keys that are data (ANT-A) stay as they are. */
export function label(key) {
  if (!/^[a-z][A-Za-z0-9_]*$/.test(key)) return key
  const words = key.replace(/_/g, ' ').replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase().split(' ').filter(Boolean)
  const text = words.map((w) => ACRONYMS[w] || w).join(' ')
  return text[0].toUpperCase() + text.slice(1)
}

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v)
const isEmpty = (v) => v === null || v === undefined || v === '' || (typeof v === 'object' && Object.keys(v).length === 0)
const isFlat = (v) => v === null || typeof v !== 'object'

function Scalar({ v }) {
  if (isEmpty(v)) return <span className="muted">none</span>
  if (typeof v === 'boolean') return v ? 'Yes' : 'No'
  if (typeof v === 'number') return <span className="tabular">{fmt(v, 2)}</span>
  return REASONS[v] || String(v)
}

function Rows({ rows }) {
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))]
  // the panel is narrow: wide or nested records read better stacked than as a table
  if (cols.length > 4 || rows.some((r) => Object.values(r).some((v) => !isFlat(v) && !isEmpty(v))))
    return <div className="dv-stack">{rows.map((r, i) => <div key={i} className="dv-item"><DataView value={r} /></div>)}</div>
  const num = (c) => rows.every((r) => isEmpty(r[c]) || typeof r[c] === 'number')
  return (
    <div className="md-table"><table>
      <thead><tr>{cols.map((c) => <th key={c} className={num(c) ? 'num' : ''}>{label(c)}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => (
        <tr key={i}>{cols.map((c) => <td key={c} className={num(c) ? 'num' : ''}><Scalar v={r[c]} /></td>)}</tr>
      ))}</tbody>
    </table></div>
  )
}

export default function DataView({ value }) {
  if (isFlat(value) || isEmpty(value)) return <Scalar v={value} />
  if (Array.isArray(value)) {
    if (value.every(isObj)) return <Rows rows={value} />
    if (value.every(isFlat)) return <span className="evidence">{value.map((v, i) => <code key={i}>{String(v)}</code>)}</span>
    return <div className="dv-stack">{value.map((v, i) => <div key={i} className="dv-item"><DataView value={v} /></div>)}</div>
  }
  return (
    <dl className="dv">
      {Object.entries(value).map(([k, v]) => {
        const block = !isEmpty(v) && (isObj(v) || (Array.isArray(v) && !v.every(isFlat)))
        return <div key={k} className={block ? 'block' : ''}><dt>{label(k)}</dt><dd><DataView value={v} /></dd></div>
      })}
    </dl>
  )
}
