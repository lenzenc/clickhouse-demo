const TZ = 'America/Chicago'
const clockFmt = new Intl.DateTimeFormat('en-US', { timeZone: TZ, hour: 'numeric', minute: '2-digit' })
const dateFmt = new Intl.DateTimeFormat('en-US', { timeZone: TZ, weekday: 'short', month: 'short', day: 'numeric' })

export const clock = (epoch: number) => clockFmt.format(epoch * 1000)
export const day = (epoch: number) => dateFmt.format(epoch * 1000)

const compactFmt = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 })
export const compact = (n: number | null | undefined) => (n == null ? '–' : compactFmt.format(n))
export const num = (n: number | null | undefined, digits = 0) =>
  n == null ? '–' : n.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits })
export const pct = (n: number | null | undefined, digits = 1) => (n == null ? '–' : `${(n * 100).toFixed(digits)}%`)
export const money = (n: number | null | undefined, digits = 0) => (n == null ? '–' : `$${num(n, digits)}`)
export const secs = (ms: number | null | undefined) => (ms == null ? '–' : `${(ms / 1000).toFixed(1)}s`)
