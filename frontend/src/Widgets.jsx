import React from 'react'
import { fmt, stamp } from './client'
import LineChart from './components/LineChart'

export function Panel({ title, sub, action, children, extra = '' }) {
  return (
    <section className={'pane ' + extra}>
      <header>
        <div>
          <h2>{title}</h2>
          {sub && <small>{sub}</small>}
        </div>
        {action}
      </header>
      {children}
    </section>
  )
}
export function Metric({ title, value, hint, tone }) {
  return (
    <div className={'metric ' + (tone || '')}>
      <label>{title}</label>
      <b>{value}</b>
      <small>{hint}</small>
    </div>
  )
}
export function Button({ children, quiet = false, ...props }) {
  return (
    <button type="button" className={'act ' + (quiet ? 'quiet' : '')} {...props}>
      {children}
    </button>
  )
}
export function Fields({ value }) {
  return (
    <dl className="facts">
      {Object.entries(value).map(([name, v]) => (
        <React.Fragment key={name}>
          <dt>{name}</dt>
          <dd>{String(v ?? '—')}</dd>
        </React.Fragment>
      ))}
    </dl>
  )
}
export function Grid({ columns, rows, empty = 'No records for this selection' }) {
  return (
    <div className="hscroll">
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => (
                <td key={j}>{v ?? '—'}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <div className="blank">{empty}</div>}
    </div>
  )
}
export function Projection({ a }) {
  const pts = (o) => o.points.map((x) => ({ x: x.day, y: x.units }))
  return (
    <Panel title="Inventory to next receipt" sub={'Planning window · ' + a.days + ' days / ' + a.model}>
      <LineChart
        series={[
          { id: 'before', label: 'Committed', color: '#ca6127', points: pts(a.before) },
          {
            id: 'after',
            label: 'With proposed transfers',
            short: 'Proposed',
            color: '#1962ac',
            points: pts(a.after),
          },
        ]}
        xMax={a.days}
        yMin={0}
        refLines={[{ y: a.position.reserve, label: 'Reserve ' + fmt(a.position.reserve) }]}
        formatY={fmt}
        formatX={(x) => 'D+' + fmt(x)}
        height={276}
        xTitle="Days from cutoff"
        yTitle="Usable units"
        tableCaption="Inventory projection"
      />
      <div className="striprow">
        <span>
          Reserve gap{' '}
          <b>
            {fmt(a.before.reserveGap)} → {fmt(a.after.reserveGap)}
          </b>
        </span>
        <span>
          Unmet demand{' '}
          <b>
            {fmt(a.before.unmet)} → {fmt(a.after.unmet)}
          </b>
        </span>
      </div>
    </Panel>
  )
}
export function Sources({ a, change }) {
  return (
    <Panel
      title="Supply alternatives"
      sub="Eligible quantities protect each donor’s projected use and reserve."
    >
      <Grid
        columns={[
          'Source',
          'Mode',
          'Travel',
          'Available',
          'Protected',
          'Capacity',
          'Proposed',
          'Status',
          ...(change ? ['Lane'] : []),
        ]}
        rows={a.candidates.map((x) => [
          x.name,
          x.mode,
          x.minutes + 'm',
          fmt(x.available),
          fmt(x.protected),
          fmt(x.capacity),
          <b>{fmt(x.proposed)}</b>,
          x.reason,
          ...(change
            ? [
                <Button quiet onClick={() => change(x.segmentId)}>
                  {x.reason === 'Closed' ? 'Reopen' : 'Close'}
                </Button>,
              ]
            : []),
        ])}
      />
      <small>
        {a.requisition
          ? 'Additional procurement needed · ' + fmt(a.requisition) + ' units'
          : 'No additional procurement needed'}{' '}
        · early gaps remain visible after a late receipt.
      </small>
    </Panel>
  )
}
export function History({ rows }) {
  return (
    <Panel title="Source evidence" sub="Daily issues · event and ingestion time, IST">
      <Grid
        columns={['Date', 'Units', 'Quality', 'Report ID', 'Received']}
        rows={rows
          .slice()
          .reverse()
          .map((x) => [
            x.date,
            fmt(x.unitsIssued),
            x.quality,
            x.eventId,
            x.ingestedAt && stamp(x.ingestedAt),
          ])}
      />
    </Panel>
  )
}
export function ForecastPlot({ run }) {
  if (!run) return null
  const r = run.result
  if (!r?.baseline)
    return (
      <div className="notice">
        Forecast {run.status} · {run.id}
        {run.status === 'queued' &&
          ' · Initial model loading can take several minutes. You can reopen this run later.'}
      </div>
    )
  const points = (rows, key) => rows.map((x, i) => ({ x: i + 1, y: x[key] }))
  const rows = r.steered || r.baseline
  const series = [{ id: 'base', label: 'Baseline P50', color: '#225da9', points: points(r.baseline, 'p50') }]
  if (r.steered)
    series.push({ id: 'text', label: 'Steered P50', color: '#be581e', points: points(r.steered, 'p50') })
  for (const q of ['p10', 'p90'])
    if (rows[0][q] != null)
      series.push({ id: q, label: q.toUpperCase(), dash: '5 3', color: '#759ca1', points: points(rows, q) })
  return (
    <Panel
      title={r.model}
      sub={'Steering · ' + r.steering + ' / ' + run.cutoff + ' / ' + run.horizon + ' days'}
    >
      <LineChart
        series={series}
        height={275}
        yMin={0}
        formatX={(x) => 'D+' + x}
        formatY={fmt}
        xTitle="Forecast day"
        yTitle="Units issued"
        tableCaption="Daily demand forecasts"
      />
      <small>Daily quantiles · no cumulative probability inferred. Run {run.id}</small>
      {run.context && (
        <div className="twocol">
          <div>
            <h3>Original note · {run.bulletinId || run.origin}</h3>
            <p className="response">{run.context}</p>
          </div>
          <div>
            <h3>Model interpretation · {r.translator || 'No translator'}</h3>
            {r.translation?.items?.series?.statements?.map((s, i) => (
              <div key={i} className="response">
                <b>
                  {s.episodes
                    .map((pair) =>
                      pair
                        .map((n) =>
                          new Date(Date.parse(run.cutoff) + (1 + n) * 86400000).toISOString().slice(0, 10),
                        )
                        .join(' to '),
                    )
                    .join(', ')}
                </b>
                <p>{s.sentence}</p>
              </div>
            )) || <p>No steered result is available. Only the baseline can be applied.</p>}
          </div>
        </div>
      )}
      {r.backtest && (
        <>
          <h3>
            14-day holdout · {r.backtest.start} to {r.backtest.end}
          </h3>
          <Grid
            columns={['Scored days', 'Chronos MAE¹', '7-day control MAE', 'P10–P90 coverage']}
            rows={[
              [
                r.backtest.observed,
                fmt(r.backtest.mae),
                fmt(r.backtest.controlMae),
                r.backtest.coverage == null ? '—' : r.backtest.coverage + '%',
              ],
            ]}
          />
          <small>
            ¹ Mean absolute error of the median prediction. Missing and stockout days are excluded. This test
            scores the baseline only.
          </small>
        </>
      )}
      {r.translation && (
        <details>
          <summary>Translated evidence</summary>
          <pre>{JSON.stringify(r.translation, null, 2)}</pre>
        </details>
      )}
    </Panel>
  )
}
