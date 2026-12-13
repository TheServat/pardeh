/** Seek the watch page's <video> element (works with any player component that renders a native video). */
export function seekPlayer(seconds: number, root: ParentNode = document): boolean {
  const video = root.querySelector('video')
  if (!video || !Number.isFinite(seconds) || seconds < 0) return false
  video.currentTime = seconds
  void video.play?.()?.catch?.(() => undefined)  // autoplay may be blocked; seeking still worked
  return true
}

/** Event-delegation helper: returns the seconds of a clicked `.ts[data-t]` anchor, or null. */
export function timestampFromEvent(e: Event): number | null {
  const a = (e.target as HTMLElement | null)?.closest?.('a.ts[data-t]') as HTMLElement | null
  if (!a) return null
  e.preventDefault()
  const n = Number(a.dataset.t)
  return Number.isFinite(n) ? n : null
}
