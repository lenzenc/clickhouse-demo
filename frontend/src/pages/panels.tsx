// Panels shared between pages.
import type { TileData } from '../lib/api'
import { chaosBands, line, MUTED, SERIES, timeChart } from '../lib/charts'
import { compact, money, num } from '../lib/format'
import { EChart } from '../components/EChart'

export function SalesChart({ tile, feed, label }: { tile: TileData; feed?: TileData; label: string }) {
  const rows = tile.rows
  const option = timeChart(
    [
      line('Today', SERIES[0], rows.map((r) => [r.t, r.current]), {
        // Only mark a promo that started inside the window; shading the whole chart says nothing.
        ...chaosBands(feed?.rows.filter((e) => e.start > rows[0]?.t), ['promo'], rows[0]?.t, rows.at(-1)?.t),
        areaStyle: { color: 'rgba(37,125,224,0.08)' },
      }),
      line('Same time last week', MUTED, rows.map((r) => [r.t, r.last_week]), { lineStyle: { width: 2, color: MUTED, type: 'dashed' } }),
    ],
    (v) => `$${compact(v)}`,
  )
  return <EChart option={option} label={label} />
}

export function PhantomTable({ tile, openStore }: { tile: TileData; openStore: (s: number) => void }) {
  if (!tile.rows.length) return <p className="py-6 text-center text-sm text-muted">✓ No phantom out-of-stocks detected.</p>
  return (
    <div className="max-h-80 overflow-auto text-xs">
      <table className="w-full">
        <thead>
          <tr><th>Store</th><th>Item</th><th>No sale for</th><th>Expected sales</th><th>System on hand</th><th>Lost revenue</th></tr>
        </thead>
        <tbody>
          {tile.rows.map((r) => (
            <tr key={`${r.store_id}-${r.sku}`}>
              <td><button className="underline decoration-dotted" onClick={() => openStore(r.store_id)}>{r.store}</button></td>
              <td>{r.product}</td>
              <td>{Math.floor(r.silent_minutes / 60)}h {r.silent_minutes % 60}m</td>
              <td>{num(r.expected_sales)}</td>
              <td>{num(r.on_hand)}</td>
              <td>{money(r.lost_revenue)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
