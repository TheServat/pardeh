export type SleepChoice = 15 | 30 | 60 | 'end'
export const SLEEP_CHOICES: SleepChoice[] = [15, 30, 60, 'end']

export interface SleepTimer { choice: SleepChoice; deadline: number | null }  // deadline in ms (performance clock); null for "end of video"

export const startSleep = (choice: SleepChoice, now: number): SleepTimer => ({ choice, deadline: choice === 'end' ? null : now + choice * 60_000 })

/** True when playback must stop now because the time is up. */
export const sleepElapsed = (s: SleepTimer | null, now: number): boolean => !!s && s.deadline !== null && now >= s.deadline

/** Whole minutes left (rounded up) for the button label; null for "end of video". */
export const sleepMinutesLeft = (s: SleepTimer | null, now: number): number | null =>
  s && s.deadline !== null ? Math.max(0, Math.ceil((s.deadline - now) / 60_000)) : null
