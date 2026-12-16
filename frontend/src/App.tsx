import { useEffect, useState } from 'react'
import { ChaosPanel } from './components/ChaosPanel'
import { Waterfall, type TraceRef } from './components/TraceExplorer'
import { useStream } from './lib/api'
import { clock, compact, day, num } from './lib/format'
import { Adoption } from './pages/Adoption'
import { Agents } from './pages/Agents'
import { Fleet } from './pages/Fleet'
import { Store } from './pages/Store'
import { StoreOps } from './pages/StoreOps'

const PAGES = {
  fleet: { label: 'Fleet overview', view: Fleet, tiles: ['kpis', 'sales_chart', 'phantom', 'store_health', 'chaos_feed'] },
  agents: { label: 'Agents', view: Agents, tiles: ['latency_chart', 'tool_errors', 'cost_chart', 'model_latency', 'tool_versions', 'unanswered', 'runaway', 'chaos_feed'] },
  ops: { label: 'Store ops', view: StoreOps, tiles: ['phantom', 'sla', 'funnel', 'promo'] },
  adoption: { label: 'Adoption vs. outcomes', view: Adoption, tiles: ['adoption'] },
  store: { label: 'Store drilldown', view: Store, tiles: ['store_sales', 'store_conversations', 'store_phantom', 'store_orders'] },
}
type PageKey = keyof typeof PAGES

function initialPage(): PageKey {
  const hash = location.hash.slice(1)
  return hash in PAGES ? (hash as PageKey) : 'fleet'
}

export default function App() {
  const [page, setPage] = useState<PageKey>(initialPage)
  const [store, setStore] = useState(1)
  const [raw, setRaw] = useState<string[]>([])
  const [chaosOpen, setChaosOpen] = useState(false)
  const [trace, setTrace] = useState<TraceRef | null>(null)
  const { meta, data, connected } = useStream(PAGES[page].tiles, store, raw)
  const View = PAGES[page].view

  useEffect(() => {
    const onHash = () => setPage(initialPage())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const go = (next: PageKey) => {
    location.hash = next
    setPage(next)
  }
  const openStore = (id: number) => {
    setStore(id)
    go('store')
  }

  return (
    <div className="mx-auto max-w-[1700px] p-4">
      <header className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold">Store Companion, observed</h1>
          <p className="text-xs text-muted">AI associate agents across 200 stores, on ClickHouse</p>
        </div>
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <span className={connected ? 'text-good' : 'text-critical'}>{connected ? '● live' : '○ disconnected'}</span>
          {meta && (
            <>
              <span className="tabular-nums" title="Simulated time, US Central">
                {day(meta.sim_now)} · <b>{clock(meta.sim_now)}</b> CT <span className="rounded bg-raised px-1.5 py-0.5 text-xs text-muted">12× time</span>
              </span>
              <span className="text-muted tabular-nums">
                <b className="text-ink">{compact(meta.total_rows)}</b> rows · +{num(meta.rows_per_sec)}/s
              </span>
            </>
          )}
          <button className="rounded border border-serious px-3 py-1.5 text-sm" onClick={() => setChaosOpen(true)}>
            ⚡ Chaos{meta?.active.length ? ` (${meta.active.length})` : ''}
          </button>
        </div>
      </header>

      <nav className="mb-4 flex flex-wrap gap-1 border-b border-line">
        {(Object.keys(PAGES) as PageKey[]).map((key) => (
          <button key={key} onClick={() => go(key)} aria-current={key === page ? 'page' : undefined}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${key === page ? 'border-blue text-ink' : 'border-transparent text-muted hover:text-ink'}`}>
            {PAGES[key].label}
          </button>
        ))}
      </nav>

      <View
        data={data}
        meta={meta}
        store={store}
        openStore={openStore}
        openTrace={setTrace}
        toggleRaw={(name) => setRaw((r) => (r.includes(name) ? r.filter((n) => n !== name) : [...r, name]))}
      />

      <ChaosPanel open={chaosOpen} onClose={() => setChaosOpen(false)} active={meta?.active ?? []} />
      {trace && <Waterfall key={trace.id} trace={trace} onClose={() => setTrace(null)} />}
    </div>
  )
}
