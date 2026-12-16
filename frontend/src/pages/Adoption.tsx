import { EChart } from '../components/EChart'
import { Tile } from '../components/Tile'
import { GRID, MUTED, SERIES, SURFACE, tooltip } from '../lib/charts'
import { compact, num, pct } from '../lib/format'
import type { Row } from '../lib/api'
import type { PageProps } from './types'

function scatter(rows: Row[], key: string, name: string, format: (v: number) => string) {
  const axis = { type: 'value', scale: true, splitLine: { lineStyle: { color: GRID } }, nameTextStyle: { color: MUTED }, nameLocation: 'middle' }
  return {
    grid: { left: 44, right: 16, top: 12, bottom: 30, containLabel: true },
    tooltip: {
      ...tooltip,
      formatter: (p: { data: { row: Row } }) =>
        `<b>${p.data.row.store}</b><br/>${num(p.data.row.convos_per_associate, 1)} conversations / associate / day<br/>${name}: ${format(p.data.row[key])}`,
    },
    xAxis: { ...axis, name: 'Agent conversations per associate per day', nameGap: 26, axisLabel: { color: MUTED } },
    yAxis: { ...axis, name, nameGap: 40, axisLabel: { color: MUTED, formatter: format } },
    series: [{
      type: 'scatter',
      symbolSize: 9,
      itemStyle: { color: SERIES[0], opacity: 0.8, borderColor: SURFACE, borderWidth: 1 },
      data: rows.map((r) => ({ value: [r.convos_per_associate, r[key]], row: r })),
    }],
  }
}

export function Adoption({ data, openStore }: PageProps) {
  const rows = data.adoption?.rows ?? []
  const click = (p: { data?: unknown }) => openStore((p.data as { row: Row }).row.store_id)
  const orders = rows.reduce((a, r) => a + r.orders, 0)

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <p className="text-sm text-muted xl:col-span-2">
        Do stores that use the agents more run better? One query joins a week of agent conversations to {compact(orders)} fulfilled orders, one dot per store.
        The data is synthetic, with this relationship built in.
      </p>
      <Tile title="Adoption vs. pick time" subtitle={`Correlation r = ${num(rows[0]?.corr_pick, 2)}`} tile={data.adoption}>
        <EChart label="Agent adoption against median pick time" height={380} onPointClick={click} option={scatter(rows, 'pick_minutes', 'Median minutes to pick', (v) => num(v))} />
      </Tile>
      <Tile title="Adoption vs. “can’t find it” questions" subtitle={`Correlation r = ${num(rows[0]?.corr_unfound, 2)}`} tile={data.adoption}>
        <EChart label="Agent adoption against unresolved location questions" height={380} onPointClick={click} option={scatter(rows, 'unfound_rate', 'Unresolved location questions', (v) => pct(v, 0))} />
      </Tile>
    </div>
  )
}
