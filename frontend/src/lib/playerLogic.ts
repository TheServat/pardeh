/** Pure helpers for the player UI (kept free of DOM so they are unit-testable). */

export const IDLE_MS = 2500

/** Controls stay visible while paused, while a menu is open, or shortly after the last pointer/key activity. */
export function controlsVisible(s: { paused: boolean; menuOpen: boolean; lastActivity: number; now: number }): boolean {
  return s.paused || s.menuOpen || s.now - s.lastActivity < IDLE_MS
}

/** Time under the pointer on the scrubber; `left`/`width` come from the track's bounding rect. */
export function hoverTime(clientX: number, left: number, width: number, duration: number): number {
  if (!(width > 0) || !(duration > 0)) return 0
  return Math.min(1, Math.max(0, (clientX - left) / width)) * duration
}

export function percent(value: number, total: number): number {
  return total > 0 && Number.isFinite(value) ? Math.min(100, Math.max(0, (value / total) * 100)) : 0
}

/** Resume bar: only meaningful once playback has really started and not when it is basically finished. */
export function resumePercent(position: number, duration: number): number {
  return position > 5 && duration > 0 && position < duration - 10 ? percent(position, duration) : 0
}

export function clampTime(t: number, duration: number): number {
  return Math.min(Math.max(t, 0), duration > 0 ? duration : 0)
}
