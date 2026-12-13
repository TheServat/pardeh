import type { SearchHit } from '../types'

export const MIN_QUERY = 2

export const searchable = (q: string): boolean => q.trim().length >= MIN_QUERY
export const watchLink = (videoId: number, start: number) => ({ path: `/watch/${videoId}`, query: { t: String(Math.floor(start)) } })
export const hitText = (h: SearchHit): string => h.segments.map((s) => s.text).join('')

/** Sequence guard: only the newest started request may apply its result (older/late ones are dropped). */
export function latest() {
  let seq = 0
  let ctl: AbortController | null = null
  return {
    begin(): { signal: AbortSignal; current: () => boolean } {
      ctl?.abort()
      ctl = new AbortController()
      const mine = ++seq
      return { signal: ctl.signal, current: () => mine === seq }
    },
    cancel(): void { seq++; ctl?.abort(); ctl = null },
  }
}
