import { useEffect, useState } from 'react'
import { Tile } from '../components/Tile'
import { getJson, type Row } from '../lib/api'
import { clock, num, secs } from '../lib/format'
import { PhantomTable, SalesChart } from './panels'
import type { PageProps } from './types'

export function Store({ data, store, openStore, openTrace }: PageProps) {
  const [stores, setStores] = useState<Row[]>([])
  useEffect(() => {
    getJson<Row[]>('/api/stores').then(setStores)
  }, [])

  const sales = data[`store_sales:${store}`]
  const phantom = data[`store_phantom:${store}`]
  const orders = data[`store_orders:${store}`]
  const conversations = data[`store_conversations:${store}`]

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <label className="text-sm text-muted xl:col-span-2">
        Store{' '}
        <select className="ml-2 rounded border border-line bg-surface px-2 py-1 text-ink" value={store} onChange={(e) => openStore(Number(e.target.value))}>
          {stores.map((s) => <option key={s.store_id} value={s.store_id}>{s.name} · {s.region}</option>)}
        </select>
      </label>

      <Tile title="Sales per minute" subtitle="This store, against last week" tile={sales}>
        {sales && <SalesChart tile={sales} label="Store sales per minute" />}
      </Tile>

      <Tile title="Agent conversations" subtitle="Latest questions from associates here" tile={conversations}>
        <div className="max-h-72 overflow-auto">
          <table className="w-full text-xs">
            <thead><tr><th>Time</th><th>Question</th><th>Outcome</th><th>Latency</th></tr></thead>
            <tbody>
              {conversations?.rows.map((r) => (
                <tr key={r.trace_id} className="cursor-pointer hover:bg-raised" onClick={() => openTrace({ id: r.trace_id, at: r.t })}>
                  <td>{clock(r.t)}</td>
                  <td><button className="text-left underline decoration-dotted">{r.question_text}</button></td>
                  <td>{r.resolved ? '✓ resolved' : r.escalated ? '↑ escalated' : '✕ unresolved'}</td>
                  <td>{secs(r.latency_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Tile>

      <Tile title="Phantom out-of-stocks" tile={phantom}>
        {phantom && <PhantomTable tile={phantom} openStore={openStore} />}
      </Tile>

      <Tile title="Oldest open orders" subtitle="Placed but not yet staged" tile={orders}>
        <div className="max-h-72 overflow-auto">
          <table className="w-full text-xs">
            <thead><tr><th>Placed</th><th>Channel</th><th>Age</th><th>Status</th></tr></thead>
            <tbody>
              {orders?.rows.map((r) => (
                <tr key={r.order_id}>
                  <td>{clock(r.placed_at)}</td>
                  <td>{r.order_channel.replace('_', ' ')}</td>
                  <td className={r.age_minutes > 75 ? 'text-critical' : ''}>{r.age_minutes > 75 && '⚠ '}{num(r.age_minutes)} min</td>
                  <td>{r.is_picked ? 'picked' : 'waiting'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Tile>
    </div>
  )
}
