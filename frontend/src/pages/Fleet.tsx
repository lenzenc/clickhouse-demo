import { Tile } from '../components/Tile'
import { UsMap } from '../components/UsMap'
import { clock, compact, day, money, num, pct, secs } from '../lib/format'
import { SalesChart } from './panels'
import type { PageProps } from './types'

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-3">
      <p className="text-xs text-muted">{label}</p>
      <p className="text-2xl font-semibold">{value}</p>
      <p className="min-h-4 text-xs text-muted">{note}</p>
    </div>
  )
}

export function Fleet({ data, openStore, toggleRaw }: PageProps) {
  const k = data.kpis?.rows[0]
  const phantom = data.phantom?.rows ?? []
  const change = k?.sales_per_min_last_week ? k.sales_per_min / k.sales_per_min_last_week - 1 : null

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:col-span-2 xl:grid-cols-7">
        <Stat label="Sales per minute" value={`$${compact(k?.sales_per_min)}`} note={change == null ? '' : `${change >= 0 ? '▲' : '▼'} ${pct(Math.abs(change))} vs last week`} />
        <Stat label="Agent conversations / min" value={num(k?.convos_per_min)} note="last 30 min" />
        <Stat label="Resolution rate" value={pct(k?.resolution_rate)} note="last 30 min" />
        <Stat label="Cost per resolved task" value={money(k?.cost_per_resolved, 4)} note="illustrative pricing" />
        <Stat label="Agent latency p95" value={secs(k?.p95_ms)} note="last 15 min" />
        <Stat label="Phantom out-of-stocks" value={data.phantom ? num(phantom.length) : '–'} note="items right now" />
        <Stat label="Orders past SLA" value={num(k?.late_orders)} note="open, over 75 min" />
      </div>

      <Tile title="Sales per minute" subtitle="Chain wide, 5-minute buckets, last 6 simulated hours" tile={data.sales_chart} onToggleRaw={() => toggleRaw('sales_chart')}>
        {data.sales_chart && <SalesChart tile={data.sales_chart} feed={data.chaos_feed} label="Sales per minute today against last week" />}
      </Tile>

      <Tile title="Store health" subtitle="Click a store to drill in" tile={data.store_health}>
        <UsMap stores={data.store_health?.rows ?? []} phantomStores={new Set(phantom.map((p) => p.store_id))} onSelect={openStore} />
      </Tile>

      <Tile title="Anomaly feed" subtitle="Injected and scripted events" tile={data.chaos_feed} className="xl:col-span-2">
        <ul className="max-h-56 space-y-1 overflow-auto text-sm">
          {data.chaos_feed?.rows.map((e, i) => (
            <li key={i} className="flex gap-3">
              <span className={e.active ? 'text-serious' : 'text-muted'}>{e.active ? '● active' : '○ ended'}</span>
              <span className="text-muted tabular-nums">{day(e.start)}, {clock(e.start)}</span>
              <span>{e.description}</span>
              <span className="text-muted">{e.source}</span>
            </li>
          ))}
        </ul>
      </Tile>
    </div>
  )
}
