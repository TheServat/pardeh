import type { SpriteInfo } from '../learningTypes'

/** CSS for the preview tile at time t: the sprite is a grid of equal tiles, one per `interval` seconds. */
export function tileStyle(s: SpriteInfo, t: number): Record<string, string> | null {
  if (s.status !== 'ready' || !s.url || !s.interval || !s.count || !s.cols || !s.rows || !s.tile_w || !s.tile_h) return null
  const i = Math.min(s.count - 1, Math.max(0, Math.floor(t / s.interval)))
  const col = i % s.cols; const row = Math.floor(i / s.cols)
  return {
    width: s.tile_w + 'px', height: s.tile_h + 'px', backgroundImage: `url(${s.url})`,
    backgroundSize: `${s.cols * s.tile_w}px ${s.rows * s.tile_h}px`, backgroundPosition: `-${col * s.tile_w}px -${row * s.tile_h}px`,
  }
}
