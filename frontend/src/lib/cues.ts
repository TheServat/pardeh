export interface Cue { start: number; end: number; text: string }

const ARROW = /^\s*(\S+)\s+-->\s+(\S+)/

export function parseTimestamp(s: string): number {
  const m = /^(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})$/.exec(s.trim())
  if (!m) return NaN
  return Number(m[1] ?? 0) * 3600 + Number(m[2]) * 60 + Number(m[3]) + Number(m[4]) / 1000
}

/** Parse WebVTT (or SRT) text; tolerant of NOTE blocks, cue ids, settings and inline tags. */
export function parseCues(content: string): Cue[] {
  const cues: Cue[] = []
  const text = content.replace(/^﻿/, '').replace(/\r\n?/g, '\n')
  for (const block of text.split(/\n{2,}/)) {
    const lines = block.split('\n')
    const i = lines.findIndex((l) => ARROW.test(l))
    if (i < 0) continue
    const m = ARROW.exec(lines[i])!
    const start = parseTimestamp(m[1]); const end = parseTimestamp(m[2])
    const body = lines.slice(i + 1).map((l) => l.replace(/<[^>]+>/g, '').trim()).filter(Boolean).join('\n')
    if (body && end > start) cues.push({ start, end, text: body })
  }
  return cues.sort((a, b) => a.start - b.start)
}

/** Cues active at time t (cues sorted by start; binary search then scan back for overlaps). */
export function activeCues(cues: Cue[], t: number): Cue[] {
  let lo = 0; let hi = cues.length
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (cues[mid].start <= t) lo = mid + 1; else hi = mid
  }
  const out: Cue[] = []
  for (let i = lo - 1; i >= 0 && i >= lo - 4; i--) if (cues[i].end > t) out.unshift(cues[i])
  return out
}

export function formatTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) sec = 0
  const h = Math.floor(sec / 3600); const m = Math.floor((sec % 3600) / 60); const s = Math.floor(sec % 60)
  const mm = String(m).padStart(h ? 2 : 1, '0'); const ss = String(s).padStart(2, '0')
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}

export function formatBytes(n: number): string {
  const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++ }
  return `${n.toFixed(i ? 1 : 0)} ${u[i]}`
}

/** Start of the previous or next line relative to t (for line-by-line jumps). A short grace keeps "previous" from sticking to the current line. */
export function cueJump(cues: Cue[], t: number, dir: 1 | -1): number | null {
  if (dir > 0) { const c = cues.find((x) => x.start > t + 0.05); return c ? c.start : null }
  for (let i = cues.length - 1; i >= 0; i--) if (cues[i].start < t - 0.6) return cues[i].start
  return null
}
