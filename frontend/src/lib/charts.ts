import type { Row } from './api'
import { clock } from './format'

export const SERIES = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']
export const ORDINAL = ['#84b9f3', '#257de0', '#0f4a96']
export const STATUS = { good: '#0aac23', warning: '#fbb315', serious: '#f18a59', critical: '#dc3c3d' }
export const INK = '#191919'
export const MUTED = '#666666'
export const GRID = '#e7e7e7'
export const AXIS = '#c2c2c2'
export const SURFACE = '#ffffff'

export const tooltip = {
  backgroundColor: SURFACE,
  borderColor: 'rgba(11,11,11,0.10)',
  textStyle: { color: INK, fontSize: 12 },
}

const axisLabel = { color: MUTED, fontSize: 11 }

/** Shared layout for simulated-time line charts. Times are epoch seconds. */
export function timeChart(series: object[], format: (v: number) => string, legend = true) {
  return {
    animationDuration: 300,
    grid: { left: 8, right: 30, top: legend ? 34 : 14, bottom: 4, containLabel: true },
    legend: legend ? { top: 0, left: 0, textStyle: { color: MUTED }, icon: 'roundRect', itemHeight: 4, itemWidth: 14 } : undefined,
    tooltip: {
      ...tooltip,
      trigger: 'axis',
      valueFormatter: (v: number | null) => (v == null ? '–' : format(v)),
      axisPointer: { type: 'line', lineStyle: { color: MUTED }, label: { show: false } },
    },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: AXIS } },
      axisLabel: { ...axisLabel, hideOverlap: true, formatter: (v: number) => clock(v / 1000) },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      axisLabel: { ...axisLabel, formatter: (v: number) => format(v) },
      splitLine: { lineStyle: { color: GRID } },
    },
    series,
  }
}

export const line = (name: string, color: string, points: [number, number | null][], extra: object = {}) => ({
  name,
  type: 'line',
  showSymbol: false,
  lineStyle: { width: 2, color },
  itemStyle: { color },
  data: points.map(([t, v]) => [t * 1000, v]),
  ...extra,
})

/** Shade injected anomalies on a time chart. */
export function chaosBands(feed: Row[] | undefined, kinds: string[], from: number, to: number) {
  const areas = (feed ?? [])
    .filter((e) => kinds.includes(e.kind) && e.end > from && e.start < to)
    .map((e, i) => [{ name: e.kind.replace('_', ' '), label: { offset: [0, (i % 4) * 13] }, xAxis: Math.max(e.start, from) * 1000 }, { xAxis: Math.min(e.end, to) * 1000 }])
  return {
    markArea: {
      silent: true,
      itemStyle: { color: 'rgba(220,60,61,0.09)' },
      label: { color: MUTED, fontSize: 10, position: 'insideTop' },
      data: areas,
    },
  }
}
