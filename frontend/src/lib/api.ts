import { useEffect, useState } from 'react'

// Rows come straight from SQL, so their shape is defined by the query.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Row = Record<string, any>

export interface TileData {
  name: string
  rows: Row[]
  ms: number
  read_rows: number
  sql: string
  raw?: boolean
  has_raw?: boolean
  error?: string
}

export interface Effect { kind: string; description: string; end: number; source: string }
export interface Meta { sim_now: number; total_rows: number; rows_per_sec: number; active: Effect[] }

/** Subscribe to server-pushed tile refreshes for the tiles on the current page. */
export function useStream(tiles: string[], store: number, raw: string[]) {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [data, setData] = useState<Record<string, TileData>>({})
  const [connected, setConnected] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const query = new URLSearchParams({ tiles: tiles.join(','), store: String(store), raw: raw.join(',') }).toString()

  useEffect(() => {
    const source = new EventSource(`/api/stream?${query}`)
    source.addEventListener('meta', (e) => {
      setMeta(JSON.parse(e.data))
      setConnected(true)
    })
    source.addEventListener('tile', (e) => {
      const tile: TileData = JSON.parse(e.data)
      const key = tile.name.startsWith('store_') && tile.name !== 'store_health' ? `${tile.name}:${store}` : tile.name
      setData((previous) => ({ ...previous, [key]: tile }))
    })
    let retry: number | undefined
    source.onerror = () => {
      setConnected(false)
      // The browser gives up for good on an HTTP error (e.g. the API restarting), so reconnect ourselves.
      if (source.readyState === EventSource.CLOSED) retry = window.setTimeout(() => setAttempt((n) => n + 1), 2000)
    }
    return () => {
      window.clearTimeout(retry)
      source.close()
    }
  }, [query, store, attempt])

  return { meta, data, connected }
}

export async function getJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`)
  return response.json()
}
