import type { Meta, TileData } from '../lib/api'
import type { TraceRef } from '../components/TraceExplorer'

export interface PageProps {
  data: Record<string, TileData>
  meta: Meta | null
  store: number
  openStore: (store: number) => void
  openTrace: (trace: TraceRef) => void
  toggleRaw: (tile: string) => void
}
