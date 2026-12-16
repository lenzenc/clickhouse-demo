import { useState } from 'react'
import { EChart } from '../components/EChart'
import { Tile } from '../components/Tile'
import { SlowestTraces } from '../components/TraceExplorer'
import { chaosBands, line, ORDINAL, SERIES, timeChart } from '../lib/charts'
import { compact, money, num, pct, secs } from '../lib/format'
import type { Row } from '../lib/api'
import type { PageProps } from './types'

// Fixed colour per entity, so a series never changes colour when the data does.
const MODELS = ['claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5']
const TOOLS = ['inventory_lookup', 'planogram_lookup', 'policy_search', 'order_status', 'price_check', 'task_list']

const points = (rows: Row[], key: string): [number, number | null][] => rows.map((r) => [r.t, r[key]])

export function Agents({ data, openTrace, toggleRaw }: PageProps) {
  const [at, setAt] = useState<number | null>(null)
  const feed = data.chaos_feed?.rows
  const latency = data.latency_chart?.rows ?? []
  const cost = data.cost_chart?.rows ?? []
  const errors = data.tool_errors?.rows ?? []
  const range = (rows: Row[]) => [rows[0]?.t, rows.at(-1)?.t] as const

  const byModel = (key: string) =>
    MODELS.map((m, i) => line(m.replace('claude-', ''), SERIES[i], points(cost.filter((r) => r.model === m), key)))

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Tile title="Agent response latency" subtitle="All agents, end to end. Click the chart to see the slowest traces at that moment." tile={data.latency_chart} onToggleRaw={() => toggleRaw('latency_chart')}>
        <EChart
          label="Agent latency percentiles"
          onAxisClick={(x) => setAt(Math.floor(x / 1000 / 120) * 120)}
          option={timeChart(
            [
              line('p50', ORDINAL[0], points(latency, 'p50'), chaosBands(feed, ['slow_model', 'break_tool', 'runaway'], ...range(latency))),
              line('p95', ORDINAL[1], points(latency, 'p95')),
              line('p99', ORDINAL[2], points(latency, 'p99')),
            ],
            secs,
          )}
        />
        {at && <SlowestTraces at={at} onPick={openTrace} />}
      </Tile>

      <Tile title="Tool error rate" subtitle="Share of tool calls that failed, by tool" tile={data.tool_errors}>
        <EChart
          label="Tool error rate by tool"
          option={timeChart(
            TOOLS.map((tool, i) =>
              line(tool, SERIES[i], points(errors.filter((r) => r.tool_name === tool), 'error_rate'), i === 0 ? chaosBands(feed, ['break_tool'], ...range(errors)) : {}),
            ),
            (v) => pct(v, 0),
          )}
        />
      </Tile>

      <Tile title="Model cost per minute" subtitle="Illustrative prices" tile={data.cost_chart}>
        <EChart label="Cost per minute by model" height={200} option={timeChart(byModel('cost_per_min'), (v) => money(v, 2))} />
        <div className="mt-2 grid grid-cols-2 gap-3">
          <div>
            <p className="text-xs text-muted">Tokens per minute</p>
            <EChart label="Tokens per minute by model" height={140} option={timeChart(byModel('tokens_per_min'), (v) => compact(v), false)} />
          </div>
          <div>
            <p className="text-xs text-muted">Prompt cache hit rate</p>
            <EChart label="Prompt cache hit rate by model" height={140} option={timeChart(byModel('cache_hit_rate'), (v) => pct(v, 0), false)} />
          </div>
        </div>
      </Tile>

      <Tile title="Latency by agent and model" subtitle="LLM calls, last 30 minutes" tile={data.model_latency}>
        <table className="w-full text-xs">
          <thead><tr><th>Agent</th><th>Model</th><th>Calls</th><th>p50</th><th>p95</th><th>p99</th><th>Cache hit</th><th>Cost</th></tr></thead>
          <tbody>
            {data.model_latency?.rows.map((r) => (
              <tr key={r.agent_name + r.model}>
                <td>{r.agent_name}</td><td>{r.model.replace('claude-', '')}</td><td>{compact(r.llm_calls)}</td>
                <td>{secs(r.p50)}</td><td>{secs(r.p95)}</td><td>{secs(r.p99)}</td><td>{pct(r.cache_hit_rate, 0)}</td><td>{money(r.cost, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <h3 className="mt-4 mb-1 text-xs font-semibold">Worst tool error rates by agent version, last 15 minutes</h3>
        <table className="w-full text-xs">
          <thead><tr><th>Tool</th><th>Agent</th><th>Version</th><th>Calls</th><th>Errors</th></tr></thead>
          <tbody>
            {data.tool_versions?.rows.slice(0, 6).map((r) => (
              <tr key={r.tool_name + r.agent_name + r.agent_version}>
                <td>{r.tool_name}</td><td>{r.agent_name}</td><td>{r.agent_version}</td><td>{num(r.tool_calls)}</td>
                <td className={r.error_rate > 0.1 ? 'text-critical' : ''}>{r.error_rate > 0.1 && '⚠ '}{pct(r.error_rate)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Tile>

      <Tile title="Questions agents can't answer" subtitle="Unresolved, grouped by question pattern" tile={data.unanswered}>
        <table className="w-full text-xs">
          <thead><tr><th>Intent</th><th>Latest example</th><th>Last hour</th><th>Hour before</th><th>Top store</th></tr></thead>
          <tbody>
            {data.unanswered?.rows.map((r) => (
              <tr key={r.question_template}>
                <td>{r.intent.replaceAll('_', ' ')}</td><td>{r.example}</td><td>{num(r.last_hour)}</td><td>{num(r.hour_before)}</td><td>#{r.top_store}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Tile>

      <Tile title="Runaway traces" subtitle="10 or more tool calls in one conversation, last 6 hours" tile={data.runaway}>
        <div className="max-h-80 overflow-auto">
          <table className="w-full text-xs">
            <thead><tr><th>Question</th><th>Agent</th><th>Tool calls</th><th>Latency</th><th>Cost</th></tr></thead>
            <tbody>
              {data.runaway?.rows.map((r) => (
                <tr key={r.trace_id} className="cursor-pointer hover:bg-raised" onClick={() => openTrace({ id: r.trace_id, at: r.t })}>
                  <td><button className="text-left underline decoration-dotted">{r.question_text}</button></td>
                  <td>{r.agent_name}</td><td>{r.tool_calls}</td><td>{secs(r.latency_ms)}</td><td>{money(r.cost_usd, 3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Tile>
    </div>
  )
}
