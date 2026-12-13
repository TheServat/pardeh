import type { Cue } from './cues'

export const MAX_OFFSET = 120

/** Shift every cue by `seconds` (indexes are preserved so edits still address the stored cue). */
export function shiftCues(cues: Cue[], seconds: number): Cue[] {
  return seconds === 0 ? cues : cues.map((c) => ({ ...c, start: Math.max(0, c.start + seconds), end: Math.max(0, c.end + seconds) }))
}

/** One 0.1 s step up or down from `current`, kept on the 0.1 grid and within +-MAX_OFFSET. */
export function stepOffset(current: number, direction: 1 | -1): number {
  const v = Math.round((current + direction * 0.1) * 10) / 10
  return Math.min(MAX_OFFSET, Math.max(-MAX_OFFSET, v)) + 0  // + 0 turns -0 into 0
}

export const formatOffset = (s: number): string => (s > 0 ? '+' : '') + s.toFixed(1) + 's'
