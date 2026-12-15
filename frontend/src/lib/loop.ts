import { activeCues, type Cue } from './cues'

/** The cue that drives sentence repeat and auto-pause: the English one when present, else the Persian one. */
export function currentCue(en: Cue[], fa: Cue[], t: number): Cue | null {
  const list = activeCues(en, t)
  const use = list.length ? list : activeCues(fa, t)
  return use.length ? use[use.length - 1] : null
}

export interface Loop { start: number; end: number }

/** Where to jump when an A-B loop is active and playback passed its end (or was seeked away); null = keep playing. */
export function loopSeek(loop: Loop | null, t: number): number | null {
  if (!loop) return null
  if (t >= loop.end - 0.03 || t < loop.start - 0.4) return loop.start
  return null
}

export interface PauseState { armed: Cue | null }

/**
 * Auto-pause after each line: arm on the cue that is playing, pause when its end is reached.
 * Seeking far away from the armed cue only disarms it, so a seek never pauses by accident.
 */
export function autoPauseStep(state: PauseState, active: Cue | null, t: number, enabled: boolean): { state: PauseState; pause: boolean } {
  if (!enabled) return { state: { armed: null }, pause: false }
  const a = state.armed
  if (a) {
    if (t >= a.end - 0.04 && t - a.end < 1) return { state: { armed: null }, pause: true }
    if (t > a.end || t < a.start - 0.2) return { state: { armed: active }, pause: false }
    return { state, pause: false }
  }
  return active ? { state: { armed: active }, pause: false } : { state, pause: false }
}

/** A-B practice section: first press sets A, second sets B (and loops), third clears. `a` without `b` is a pending marker. */
export interface AbState { a: number | null; b: number | null }
export const AB_EMPTY: AbState = { a: null, b: null }
export function abPress(s: AbState, t: number): AbState {
  if (s.a === null) return { a: t, b: null }
  if (s.b === null) return t - s.a >= 0.5 ? { a: s.a, b: t } : { a: t, b: null }  // B must come after A
  return AB_EMPTY
}
export const abLoop = (s: AbState): Loop | null => (s.a !== null && s.b !== null ? { start: s.a, end: s.b } : null)
