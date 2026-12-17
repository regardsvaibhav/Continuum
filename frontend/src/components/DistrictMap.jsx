import { MapContainer, TileLayer, CircleMarker, Polyline, Tooltip, Marker, useMap } from 'react-leaflet'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect } from 'react'
import { STATUS, fmt, dayLabel } from '../format'

const storeIcon = L.divIcon({
  className: '',
  html: '<div style="width:12px;height:12px;background:#666;border:2px solid #fff;box-shadow:0 0 0 1px #666;border-radius:2px"></div>',
  iconSize: [12, 12], iconAnchor: [6, 6],
})

function FitOnce({ bounds }) {
  const map = useMap()
  useEffect(() => { map.fitBounds(bounds, { padding: [20, 20] }) }, []) // eslint-disable-line
  return null
}

export default function DistrictMap({ reference, overview, scenario, selected, onSelect, transfers = [] }) {
  const rows = overview?.facilities || []
  const byId = Object.fromEntries(reference.facilities.map((f) => [f.facilityId, f]))
  const delays = scenario.segmentDelays || {}
  const closed = new Set(scenario.closedSegments || [])
  const bounds = [[33.4, 73.85], [34.7, 75.45]]

  return (
    <div className="mapwrap">
      <MapContainer bounds={bounds} style={{ height: '100%', width: '100%' }} scrollWheelZoom zoomControl>
        <FitOnce bounds={bounds} />
        <TileLayer attribution='&copy; OpenStreetMap contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" opacity={0.75} />
        {reference.segments.map((s) => {
          const isClosed = closed.has(s.segmentId)
          const delayed = delays[s.segmentId] > 0
          return (
            <Polyline key={s.segmentId} positions={s.path}
              pathOptions={{ color: isClosed ? '#dc3c3d' : delayed ? '#f18a59' : '#7a7a7a', weight: isClosed || delayed ? 4 : 2.5,
                dashArray: isClosed ? '6 6' : delayed ? '10 6' : undefined, opacity: 0.9 }}>
              <Tooltip sticky>
                <b>{s.name}</b><br />
                {isClosed ? 'Closed in this scenario' : delayed ? `Delayed +${delays[s.segmentId]} days` : 'Open'}<br />
                <span style={{ color: '#666' }}>{s.source} · {new Date(s.reportedAt).toLocaleTimeString('en-IN', { timeStyle: 'short' })} IST</span>
              </Tooltip>
            </Polyline>
          )
        })}
        {transfers.filter((t) => ['RESERVED', 'DISPATCHED'].includes(t.state)).map((t) => byId[t.from] && byId[t.to] && (
          <Polyline key={t.transferId} positions={[[byId[t.from].lat, byId[t.from].lon], [byId[t.to].lat, byId[t.to].lon]]}
            pathOptions={{ color: '#00b894', weight: 4, opacity: 0.9 }}>
            <Tooltip>{t.state.toLowerCase()} transfer · {fmt(t.units)} units · {t.from} → {t.to}</Tooltip>
          </Polyline>
        ))}
        {rows.filter((r) => r.type === 'warehouse').map((r) => (
          <Marker key={r.facilityId} position={[r.lat, r.lon]} icon={storeIcon}>
            <Tooltip><b>{r.name}</b><br />Usable: {fmt(r.usable)} units</Tooltip>
          </Marker>
        ))}
        {rows.filter((r) => r.type === 'hospital').map((r) => {
          const st = STATUS[r.status] || STATUS.ok
          const isSel = r.facilityId === selected
          return (
            <CircleMarker key={r.facilityId} center={[r.lat, r.lon]} radius={isSel ? 11 : 8}
              pathOptions={{ color: isSel ? '#191919' : '#ffffff', weight: isSel ? 3 : 2, fillColor: st.color, fillOpacity: 1 }}
              eventHandlers={{ click: () => onSelect(r.facilityId) }}>
              <Tooltip direction="top" offset={[0, -6]}>
                <b>{r.name}</b> <span style={{ color: '#666' }}>{r.facilityId}</span><br />
                {st.icon} {st.label}<br />
                Cover {fmt(r.coverDays, 1)} days · next delivery {r.deliveryDays === null ? <b>blocked</b> : dayLabel(r.deliveryDays)}<br />
                {r.demandGap > 0 && <>Unmet demand {fmt(r.demandGap)} · </>}{r.reserveGap > 0 && <>reserve gap {fmt(r.reserveGap)}</>}
              </Tooltip>
            </CircleMarker>
          )
        })}
      </MapContainer>
      <div className="map-legend">
        {['critical', 'warning', 'ok'].map((k) => (
          <div key={k}><span className="dot" style={{ background: STATUS[k].color }} />{STATUS[k].icon} {STATUS[k].label}</div>
        ))}
        <div><span style={{ width: 10, height: 10, background: '#666', display: 'inline-block', borderRadius: 2 }} />Store / depot</div>
        <div><span style={{ width: 16, borderTop: '3px dashed #dc3c3d' }} />Closed road</div>
        <div><span style={{ width: 16, borderTop: '3px dashed #f18a59' }} />Delayed road</div>
      </div>
      {overview && (
        <div className="counts">
          <b>{overview.product.label}</b><br />
          {['critical', 'warning', 'ok'].map((k) => (
            <span key={k} style={{ marginRight: 10 }}><span className="dot" style={{ background: STATUS[k].color }} /> {overview.counts[k]} {k === 'ok' ? 'covered' : k}</span>
          ))}
        </div>
      )}
    </div>
  )
}
