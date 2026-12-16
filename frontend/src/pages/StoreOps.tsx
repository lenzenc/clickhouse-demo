import { EChart } from '../components/EChart'
import { Tile } from '../components/Tile'
import { line, MUTED, SERIES, timeChart, tooltip, GRID } from '../lib/charts'
import { compact, num, pct } from '../lib/format'
import { PhantomTable } from './panels'
import type { PageProps } from './types'

const STAGES = ['placed', 'picking', 'picked', 'staged', 'handed_off']

export function StoreOps({ data, openStore }: PageProps) {
  const funnel = data.funnel?.rows ?? []
  const promo = data.promo?.rows ?? []
  const funnelOption = {
    grid: { left: 8, right: 40, top: 34, bottom: 4, containLabel: true },
    legend: { top: 0, left: 0, textStyle: { color: MUTED } },
    tooltip: { ...tooltip, trigger: 'axis', valueFormatter: (v: number) => pct(v) },
    xAxis: { type: 'value', max: 1, axisLabel: { color: MUTED, formatter: (v: number) => pct(v, 0) }, splitLine: { lineStyle: { color: GRID } } },
    yAxis: { type: 'category', inverse: true, data: STAGES.map((s) => s.replace('_', ' ')), axisLabel: { color: MUTED } },
    series: funnel.map((r, i) => ({
      name: r.order_channel.replace('_', ' '),
      type: 'bar',
      barMaxWidth: 14,
      barGap: '15%',
      itemStyle: { color: SERIES[i], borderRadius: [0, 4, 4, 0] },
      label: { show: true, position: 'right', color: MUTED, fontSize: 10, formatter: (p: { value: number }) => pct(p.value, 0) },
      data: STAGES.map((s) => (r.placed ? r[s] / r.placed : 0)),
    })),
  }

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Tile title="Phantom out-of-stocks" subtitle="The system shows stock, but a normally fast item has stopped selling" tile={data.phantom} className="xl:col-span-2">
        {data.phantom && <PhantomTable tile={data.phantom} openStore={openStore} />}
      </Tile>

      <Tile title="Stores breaching pickup SLA" subtitle="Open orders not staged within 75 minutes" tile={data.sla}>
        <table className="w-full text-xs">
          <thead><tr><th>Store</th><th>Open</th><th>Late</th><th>Late rate, 4h</th><th>Oldest</th></tr></thead>
          <tbody>
            {data.sla?.rows.map((r) => (
              <tr key={r.store_id}>
                <td><button className="underline decoration-dotted" onClick={() => openStore(r.store_id)}>{r.store}</button></td>
                <td>{num(r.open_orders)}</td>
                <td className={r.open_late >= 30 ? 'text-critical' : ''}>{r.open_late >= 30 && '⚠ '}{num(r.open_late)}</td>
                <td>{pct(r.late_rate)}</td>
                <td>{r.oldest_minutes} min</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Tile>

      <Tile title="Pickup and drive-up funnel" subtitle="windowFunnel over orders placed 1 to 5 hours ago" tile={data.funnel}>
        <EChart label="Order funnel by channel" height={300} option={funnelOption} />
      </Tile>

      <Tile title="Promo lift" subtitle={promo[0]?.description ?? 'No promo running. Launch one from the chaos panel.'} tile={data.promo} className="xl:col-span-2">
        <EChart
          label="Units sold of the promoted item against last week"
          option={timeChart(
            [
              line('Units per 15 min', SERIES[0], promo.map((r) => [r.t, r.units]), {
                markLine: {
                  silent: true,
                  symbol: 'none',
                  lineStyle: { color: MUTED },
                  label: { formatter: 'promo starts', color: MUTED },
                  data: promo[0] ? [{ xAxis: promo[0].promo_start * 1000 }] : [],
                },
              }),
              line('Same time last week', MUTED, promo.map((r) => [r.t, r.units_last_week]), { lineStyle: { width: 2, color: MUTED, type: 'dashed' } }),
            ],
            (v) => compact(v),
          )}
        />
      </Tile>
    </div>
  )
}
