import * as echarts from 'echarts'
import { useEffect, useRef } from 'react'

interface Props {
  option: object
  height?: number
  label: string
  onPointClick?: (params: echarts.ECElementEvent) => void
  /** Click anywhere in the plot: receives the x value under the cursor. */
  onAxisClick?: (x: number) => void
}

export function EChart({ option, height = 260, label, onPointClick, onAxisClick }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const handlers = useRef({ onPointClick, onAxisClick })

  useEffect(() => {
    handlers.current = { onPointClick, onAxisClick }
  })

  useEffect(() => {
    const instance = echarts.init(host.current!)
    chart.current = instance
    instance.on('click', (p) => handlers.current.onPointClick?.(p))
    instance.getZr().on('click', (event) => {
      if (!handlers.current.onAxisClick || !instance.containPixel('grid', [event.offsetX, event.offsetY])) return
      const [x] = instance.convertFromPixel('grid', [event.offsetX, event.offsetY])
      handlers.current.onAxisClick(x)
    })
    const observer = new ResizeObserver(() => instance.resize())
    observer.observe(host.current!)
    return () => {
      observer.disconnect()
      instance.dispose()
    }
  }, [])

  useEffect(() => {
    // Stable ids let ECharts update series in place instead of re-animating them on every refresh.
    const { series } = option as { series?: { name?: string }[] }
    const next = series ? { ...option, series: series.map((s, i) => ({ id: s.name ?? String(i), ...s })) } : option
    chart.current?.setOption(next as echarts.EChartsCoreOption, { replaceMerge: ['series'] })
  }, [option])

  return <div ref={host} role="img" aria-label={label} style={{ height }} />
}
