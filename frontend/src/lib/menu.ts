import type { IconName } from './icons'

export interface MenuItem {
  id: string
  label: string
  icon?: IconName
  danger?: boolean
  /** Destructive items ask once more: the first activation arms the item, the second runs it. */
  confirm?: boolean
  confirmLabel?: string
  disabled?: boolean
  separatorBefore?: boolean
  children?: MenuItem[]
}

export interface Rect { left: number; top: number; right: number; bottom: number }
export interface Placement { left: number; top: number; above: boolean }

const MARGIN = 8
const GAP = 6

/**
 * Position a menu panel under its trigger (fixed coordinates), aligned to the trigger's inline start,
 * flipping horizontally and vertically when it would leave the viewport, then clamped inside it.
 */
export function placeMenu(trigger: Rect, size: { width: number; height: number }, view: { width: number; height: number }, rtl: boolean): Placement {
  let left = rtl ? trigger.right - size.width : trigger.left
  if (left < MARGIN || left + size.width > view.width - MARGIN) left = rtl ? trigger.left : trigger.right - size.width  // flip to the other edge
  left = Math.min(Math.max(left, MARGIN), Math.max(MARGIN, view.width - size.width - MARGIN))
  const below = view.height - trigger.bottom - GAP - MARGIN
  const above = trigger.top - GAP - MARGIN
  const flip = size.height > below && above > below
  const top = flip ? trigger.top - GAP - size.height : trigger.bottom + GAP
  return { left, top: Math.min(Math.max(top, MARGIN), Math.max(MARGIN, view.height - size.height - MARGIN)), above: flip }
}

/** Next enabled index in `dir`, wrapping around; -1 when nothing is enabled. */
export function stepIndex(items: { disabled?: boolean }[], from: number, dir: 1 | -1): number {
  const n = items.length
  for (let i = 1; i <= n; i++) {
    const k = (((from + dir * i) % n) + n) % n
    if (!items[k].disabled) return k
  }
  return -1
}

/** First enabled item (after `from`, wrapping) whose label starts with the typed text. */
export function typeahead(items: { label: string; disabled?: boolean }[], typed: string, from: number): number {
  const q = typed.toLowerCase()
  if (!q) return -1
  const n = items.length
  const start = typed.length === 1 ? from + 1 : from  // repeating one letter cycles through matches
  for (let i = 0; i < n; i++) {
    const k = (((start + i) % n) + n) % n
    if (!items[k].disabled && items[k].label.toLowerCase().startsWith(q)) return k
  }
  return -1
}
