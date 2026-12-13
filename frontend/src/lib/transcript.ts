import type { Cue } from './cues'

/** One transcript line: an English cue with the Persian cues that overlap it (or Persian only when there is no English). */
export interface Row { key: number; start: number; end: number; en?: string; fa?: string; enIndex?: number; faIndexes: number[] }

const overlap = (a: Cue, b: Cue) => Math.min(a.end, b.end) - Math.max(a.start, b.start)
const mid = (c: Cue) => (c.start + c.end) / 2

export function buildRows(en: Cue[], fa: Cue[]): Row[] {
  if (!en.length) return fa.map((c, i) => ({ key: i, start: c.start, end: c.end, fa: c.text, faIndexes: [i] }))
  const rows: Row[] = en.map((c, i) => ({ key: i, start: c.start, end: c.end, en: c.text, enIndex: i, faIndexes: [] }))
  fa.forEach((f, fi) => {  // each Persian cue joins the English cue it overlaps most, else the nearest one
    let best = 0; let bestScore = -Infinity
    for (let i = 0; i < en.length; i++) {
      const o = overlap(f, en[i]); const score = o > 0 ? 1e6 + o : -Math.abs(mid(f) - mid(en[i]))
      if (score > bestScore) { best = i; bestScore = score }
    }
    rows[best].faIndexes.push(fi)
  })
  for (const r of rows) if (r.faIndexes.length) r.fa = r.faIndexes.map((i) => fa[i].text).join('\n')
  return rows
}

/** Index of the last row that started at or before t (-1 before the first row). */
export function rowAt(rows: Row[], t: number): number {
  let lo = 0; let hi = rows.length
  while (lo < hi) { const m = (lo + hi) >> 1; if (rows[m].start <= t) lo = m + 1; else hi = m }
  return lo - 1
}

export function filterRows(rows: Row[], query: string): Row[] {
  const q = query.trim().toLowerCase()
  if (!q) return rows
  return rows.filter((r) => (r.en ?? '').toLowerCase().includes(q) || (r.fa ?? '').toLowerCase().includes(q))
}

/** Auto-scroll follows playback unless the user scrolled recently. */
export const FOLLOW_PAUSE_MS = 4000
export const shouldFollow = (now: number, pausedUntil: number): boolean => now >= pausedUntil
