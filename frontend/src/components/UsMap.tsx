import * as echarts from 'echarts'
import type { FeatureCollection } from 'geojson'
import { feature } from 'topojson-client'
import type { GeometryCollection, Topology } from 'topojson-specification'
import states from 'us-atlas/states-10m.json'
import type { Row } from '../lib/api'
import { AXIS, MUTED, STATUS, SURFACE, tooltip } from '../lib/charts'
import { compact, pct } from '../lib/format'
import { EChart } from './EChart'

// Lower 48 only: drop Alaska, Hawaii and territories.
const topology = states as unknown as Topology<{ states: GeometryCollection }>
const all = feature(topology, topology.objects.states) as FeatureCollection
echarts.registerMap('usa', {
  ...all,
  features: all.features.filter((f) => Number(f.id) <= 56 && !['02', '15'].includes(String(f.id))),
} as never)

const LEVELS = [
  { key: 'good', label: 'Healthy', symbol: 'circle' },
  { key: 'warning', label: 'Agents struggling', symbol: 'rect' },
  { key: 'serious', label: 'Phantom out-of-stock', symbol: 'triangle' },
  { key: 'critical', label: 'Pickup SLA breach', symbol: 'diamond' },
] as const

function level(store: Row, phantomStores: Set<number>) {
  if (store.open_late >= 30) return 'critical'
  if (phantomStores.has(store.store_id)) return 'serious'
  if (store.conversations >= 20 && store.unresolved_rate > 0.2) return 'warning'
  return 'good'
}

export function UsMap({ stores, phantomStores, onSelect }: {
  stores: Row[]
  phantomStores: Set<number>
  onSelect: (store: number) => void
}) {
  const option = {
    animation: false, // 200 points refreshed every 2s: redraw in place
    legend: { bottom: 0, textStyle: { color: MUTED }, data: LEVELS.map((l) => l.label) },
    tooltip: {
      ...tooltip,
      formatter: (p: { data: { store: Row; status: string } }) => {
        const s = p.data.store
        return `<b>${s.name}</b><br/>${p.data.status}<br/>Sales, last hour: $${compact(s.revenue)}<br/>Late orders: ${s.open_late} of ${s.open_orders} open<br/>Unresolved questions: ${pct(s.unresolved_rate)}`
      },
    },
    geo: {
      map: 'usa',
      roam: false,
      aspectScale: 0.8,
      top: 0,
      bottom: 30,
      itemStyle: { areaColor: '#f0f0f0', borderColor: AXIS },
      emphasis: { disabled: true },
    },
    series: LEVELS.map((l) => ({
      name: l.label,
      type: 'scatter',
      coordinateSystem: 'geo',
      symbol: l.symbol,
      z: l.key === 'good' ? 2 : 3,
      itemStyle: { color: STATUS[l.key], borderColor: SURFACE, borderWidth: 1, opacity: l.key === 'good' ? 0.75 : 1 },
      data: stores
        .filter((s) => level(s, phantomStores) === l.key)
        .map((s) => ({
          value: [s.lon, s.lat],
          symbolSize: l.key === 'good' ? Math.min(14, 6 + Math.sqrt(s.revenue ?? 0) / 90) : l.key === 'warning' ? 9 : 15,
          store: s,
          status: l.label,
        })),
    })),
  }
  return (
    <EChart
      option={option}
      height={360}
      label="Map of stores coloured by health"
      onPointClick={(p) => onSelect((p.data as { store: Row }).store.store_id)}
    />
  )
}
