import { useState, type ReactNode } from 'react'
import type { TileData } from '../lib/api'
import { compact } from '../lib/format'

interface Props {
  title: string
  subtitle?: string
  tile?: TileData
  children: ReactNode
  className?: string
  onToggleRaw?: () => void
}

const button = 'rounded border border-line px-2 py-0.5 text-xs text-muted hover:text-ink'

export function Tile({ title, subtitle, tile, children, className = '', onToggleRaw }: Props) {
  const [view, setView] = useState<'chart' | 'sql' | 'table'>('chart')
  const toggle = (next: 'sql' | 'table') => setView(view === next ? 'chart' : next)
  const columns = tile?.rows[0] ? Object.keys(tile.rows[0]) : []

  return (
    <section className={`flex min-w-0 flex-col rounded-lg border border-line bg-surface p-4 ${className}`}>
      <header className="mb-2 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold">{title}</h2>
          {subtitle && <p className="text-xs text-muted">{subtitle}</p>}
        </div>
        {tile && (
          <div className="flex items-center gap-1.5">
            <span className="rounded bg-raised px-2 py-0.5 text-xs tabular-nums text-muted" title="Query time · rows read by ClickHouse">
              <span className="text-ink">{tile.ms.toFixed(0)} ms</span> · {compact(tile.read_rows)} rows
            </span>
            {tile.has_raw && onToggleRaw && (
              <button className={button} onClick={onToggleRaw} title="Compare the raw table with the materialized view">
                {tile.raw ? 'raw table' : 'rollup'} ⇄
              </button>
            )}
            <button className={button} aria-pressed={view === 'table'} onClick={() => toggle('table')}>Data</button>
            <button className={button} aria-pressed={view === 'sql'} onClick={() => toggle('sql')}>SQL</button>
          </div>
        )}
      </header>
      {tile?.error && <p className="mb-2 text-xs text-critical">⚠ {tile.error}</p>}
      {view === 'sql' && (
        <pre className="max-h-80 overflow-auto rounded bg-page p-3 text-[11px] leading-relaxed text-muted">{tile?.sql}</pre>
      )}
      {view === 'table' && (
        <div className="max-h-80 overflow-auto text-xs">
          <table className="w-full">
            <thead><tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>
              {tile?.rows.map((row, i) => (
                <tr key={i}>{columns.map((c) => <td key={c}>{JSON.stringify(row[c])}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className={view === 'chart' ? 'min-h-0 flex-1' : 'hidden'}>
        {tile ? children : <p className="py-10 text-center text-sm text-muted">Waiting for data…</p>}
      </div>
    </section>
  )
}
