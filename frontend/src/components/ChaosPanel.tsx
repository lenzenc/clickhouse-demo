import { useState } from 'react'
import { getJson, type Effect } from '../lib/api'
import { clock } from '../lib/format'

const ACTIONS = [
  { kind: 'break_tool', label: 'Break inventory_lookup', watch: 'Agents → tool error rate', seconds: '~10s' },
  { kind: 'slow_model', label: 'Slow down Sonnet (4×)', watch: 'Agents → latency percentiles', seconds: '~10s' },
  { kind: 'runaway', label: 'Runaway agent loops', watch: 'Agents → runaway traces', seconds: '~10s' },
  { kind: 'freeze_sku', label: 'Freeze a SKU on the shelf', watch: 'Store ops → phantom out-of-stock', seconds: '1–5 min' },
  { kind: 'understaffed', label: 'Order surge, short staffed', watch: 'Store ops → SLA breaches', seconds: 'backlog ~30s, breaches ~6 min' },
  { kind: 'promo', label: 'Launch a promo', watch: 'Store ops → promo lift', seconds: '~1 min' },
]

export function ChaosPanel({ open, onClose, active }: { open: boolean; onClose: () => void; active: Effect[] }) {
  const [message, setMessage] = useState('')
  if (!open) return null

  const inject = async (kind: string) => {
    try {
      const result = await getJson<{ description: string }>('/api/chaos', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ kind, sim_hours: 3 }),
      })
      setMessage(`Injected: ${result.description}`)
    } catch (error) {
      setMessage(`Failed: ${String(error)}`)
    }
  }

  return (
    <aside className="fixed inset-y-0 right-0 z-20 w-96 max-w-full overflow-auto border-l border-line bg-surface p-5 shadow-2xl">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="font-semibold">Chaos panel</h2>
        <button className="rounded border border-line px-3 py-1 text-sm" onClick={onClose}>Close</button>
      </div>
      <p className="mb-4 text-xs text-muted">Each injection lasts 3 simulated hours (15 minutes on your clock).</p>
      <div className="space-y-2">
        {ACTIONS.map((a) => (
          <button key={a.kind} onClick={() => inject(a.kind)} className="block w-full rounded border border-line bg-raised p-3 text-left hover:border-blue">
            <span className="block text-sm font-medium">{a.label}</span>
            <span className="block text-xs text-muted">Watch {a.watch} ({a.seconds})</span>
          </button>
        ))}
      </div>
      {message && <p className="mt-3 text-sm" role="status">{message}</p>}
      <h3 className="mt-6 mb-2 text-sm font-semibold">Active now ({active.length})</h3>
      <ul className="space-y-1 text-xs text-muted">
        {active.map((e, i) => (
          <li key={i}>⚠ {e.description} (until {clock(e.end)}, {e.source})</li>
        ))}
      </ul>
      <button className="mt-4 rounded border border-line px-3 py-1.5 text-sm" onClick={() => fetch('/api/chaos', { method: 'DELETE' }).then(() => setMessage('All anomalies cleared.'))}>
        Clear all anomalies
      </button>
    </aside>
  )
}
