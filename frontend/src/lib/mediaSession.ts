export interface SessionInfo { title: string; artist?: string; artwork?: string }
export interface SessionHandlers {
  play: () => void; pause: () => void; seekTo: (s: number) => void; seekBy: (d: number) => void
  next?: () => void; prev?: () => void
}
type MediaSessionLike = { metadata: unknown; playbackState: string; setActionHandler: (a: string, h: (() => void) | ((d: { seekTime?: number; seekOffset?: number }) => void) | null) => void }

/** Lock-screen / media-key integration. Returns a cleanup. Does nothing where the API is missing. */
export function bindMediaSession(info: SessionInfo, h: SessionHandlers, nav: { mediaSession?: unknown } = navigator, Meta: unknown = (globalThis as { MediaMetadata?: unknown }).MediaMetadata): () => void {
  const ms = nav.mediaSession as MediaSessionLike | undefined
  if (!ms) return () => undefined
  if (typeof Meta === 'function') {
    ms.metadata = new (Meta as new (i: unknown) => unknown)({ title: info.title, artist: info.artist ?? 'Pisheyar', artwork: info.artwork ? [{ src: info.artwork, sizes: '480x270' }] : [] })
  }
  const set = (a: string, fn: ((d: { seekTime?: number; seekOffset?: number }) => void) | null) => { try { ms.setActionHandler(a, fn) } catch { /* action not supported by this browser */ } }
  set('play', h.play); set('pause', h.pause)
  set('seekto', (d) => { if (typeof d.seekTime === 'number') h.seekTo(d.seekTime) })
  set('seekbackward', (d) => h.seekBy(-(d.seekOffset ?? 10))); set('seekforward', (d) => h.seekBy(d.seekOffset ?? 10))
  set('nexttrack', h.next ?? null); set('previoustrack', h.prev ?? null)  // null hides the button
  return () => { for (const a of ['play', 'pause', 'seekto', 'seekbackward', 'seekforward', 'nexttrack', 'previoustrack']) set(a, null); ms.playbackState = 'none' }
}
