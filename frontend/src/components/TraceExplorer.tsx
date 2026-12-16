import { useEffect, useState } from 'react'
import { getJson, type Row } from '../lib/api'
import { SERIES, STATUS } from '../lib/charts'
import { clock, compact, money, num, secs } from '../lib/format'

export type TraceRef = { id: string; at: number }
interface Trace { spans: Row[]; conversation: Row | null; ms: number; read_rows: number }

const KIND_COLOR: Record<string, string> = { agent: SERIES[6], llm: SERIES[0], tool: SERIES[2] }

export function Waterfall({ trace, onClose }: { trace: TraceRef; onClose: () => void }) {
  const [result, setResult] = useState<Trace | null>(null)

  useEffect(() => {
    getJson<Trace>(`/api/trace/${trace.id}?at=${trace.at}`).then(setResult)
  }, [trace.id, trace.at])

  const spans = result?.spans ?? []
  const start = spans[0]?.start_ms ?? 0
  const total = spans[0]?.duration_ms || 1

  return (
    <div className="fixed inset-y-0 right-0 z-30 w-full max-w-3xl overflow-auto border-l border-line bg-surface p-5 shadow-2xl">
      <div className="mb-3 flex items-start justify-between gap-4">
        <div>
          <h2 className="font-semibold">Trace {trace.id}</h2>
          {result && (
            <p className="text-xs text-muted">
              {spans.length} spans fetched in {result.ms.toFixed(0)} ms, reading {compact(result.read_rows)} rows · store #{spans[0]?.store_id}
            </p>
          )}
        </div>
        <button className="rounded border border-line px-3 py-1 text-sm" onClick={onClose}>Close</button>
      </div>
      {!result && <p className="text-sm text-muted">Loading…</p>}
      {result?.conversation && (
        <p className="mb-4 rounded bg-raised p-3 text-sm">
          “{result.conversation.question_text}”
          <span className="ml-2 text-muted">
            {result.conversation.resolved ? '✓ resolved' : result.conversation.escalated ? '↑ escalated to a person' : '✕ unresolved'}
          </span>
        </p>
      )}
      <ul className="space-y-1">
        {spans.map((s) => (
          <li key={s.span_id} className="grid grid-cols-[13rem_1fr_4rem] items-center gap-2 text-xs" title={Object.entries(s.attributes ?? {}).filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`).join('\n')}>
            <span className="truncate">
              <span className="text-muted">{s.span_kind}</span>{' '}
              {s.span_kind === 'agent' ? `${s.agent_name} v${s.agent_version}` : s.tool_name || s.model}
              {s.status === 'error' && <span style={{ color: STATUS.critical }}> ⚠ {s.error_type || 'error'}</span>}
            </span>
            <span className="relative h-3 rounded bg-page">
              <span
                className="absolute h-3 rounded"
                style={{
                  left: `${(100 * (s.start_ms - start)) / total}%`,
                  width: `${Math.max(0.4, (100 * s.duration_ms) / total)}%`,
                  background: s.status === 'error' ? STATUS.critical : KIND_COLOR[s.span_kind],
                }}
              />
            </span>
            <span className="text-right tabular-nums">{secs(s.duration_ms)}</span>
          </li>
        ))}
      </ul>
      {result && (
        <p className="mt-4 text-xs text-muted">
          {num(spans.reduce((a, s) => a + s.input_tokens, 0))} input tokens ({num(spans.reduce((a, s) => a + s.cached_tokens, 0))} cached),{' '}
          {num(spans.reduce((a, s) => a + s.output_tokens, 0))} output · {money(spans.reduce((a, s) => a + s.cost_usd, 0), 4)}
        </p>
      )}
    </div>
  )
}

export function SlowestTraces({ at, onPick }: { at: number; onPick: (t: TraceRef) => void }) {
  const [result, setResult] = useState<{ rows: Row[]; ms: number; read_rows: number } | null>(null)

  useEffect(() => {
    getJson<{ rows: Row[]; ms: number; read_rows: number }>(`/api/traces?at=${at}`).then(setResult)
  }, [at])

  return (
    <div className="mt-3 border-t border-line pt-3 text-xs">
      <p className="mb-1 text-muted">
        Slowest traces at {clock(at)} {result && `(${result.ms.toFixed(0)} ms, ${compact(result.read_rows)} rows)`}. Click one for its waterfall.
      </p>
      <div className="max-h-52 overflow-auto">
        <table className="w-full">
          <thead><tr><th>Agent</th><th>Store</th><th>Duration</th><th>Status</th></tr></thead>
          <tbody>
            {result?.rows.map((r) => (
              <tr key={r.trace_id} className="cursor-pointer hover:bg-raised" onClick={() => onPick({ id: r.trace_id, at: r.t })}>
                <td><button className="underline decoration-dotted">{r.agent_name} v{r.agent_version}</button></td>
                <td>#{r.store_id}</td>
                <td>{secs(r.duration_ms)}</td>
                <td>{r.status === 'error' ? '⚠ error' : 'ok'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
