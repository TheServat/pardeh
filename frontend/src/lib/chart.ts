export interface Bar { x: number; y: number; w: number; h: number; value: number; index: number }

/**
 * Bar geometry for a time series. `rtl` mirrors the time axis so the newest day sits at the inline
 * start (left) in right-to-left layouts, the usual reading direction there. Zero values keep a 0-height bar.
 */
export function barGeometry(values: number[], width: number, height: number, rtl: boolean, gap = 0.25): { bars: Bar[]; max: number } {
  const n = values.length
  const max = Math.max(0, ...values)
  if (!n) return { bars: [], max }
  const slot = width / n
  const w = slot * (1 - gap)
  const bars = values.map((value, i) => {
    const h = max > 0 ? (value / max) * height : 0
    const col = rtl ? n - 1 - i : i
    return { x: col * slot + (slot - w) / 2, y: height - h, w, h, value, index: i }
  })
  return { bars, max }
}

/** Seconds to a short label, e.g. 95 -> "1m", 5400 -> "1h 30m" (plain digits; the page formats with Intl). */
export function minutes(seconds: number): number { return Math.round(seconds / 60) }
export function formatDuration(seconds: number): string {
  const m = minutes(seconds)
  return m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}m`
}
