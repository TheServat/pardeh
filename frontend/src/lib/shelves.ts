import { resumePercent } from './playerLogic'
import type { Video } from '../types'

export interface Shelf { key: string; title: string; videos: Video[] }

/** Videos that were started but not finished, most recently added first. */
export function continueWatching(videos: Video[]): Video[] {
  return videos.filter((v) => v.playable && resumePercent(v.position, v.duration) > 0)
}

/** One shelf per category that has playable videos; the largest shelves first. */
export function categoryShelves(videos: Video[]): Shelf[] {
  const map = new Map<string, Video[]>()
  for (const v of videos) {
    if (!v.playable) continue
    for (const c of v.categories) map.set(c, [...(map.get(c) ?? []), v])
  }
  return [...map.entries()].map(([title, vs]) => ({ key: 'c:' + title, title, videos: vs })).sort((a, b) => b.videos.length - a.videos.length)
}

export function totalDuration(videos: Video[]): number {
  return videos.reduce((n, v) => n + (v.duration || 0), 0)
}

/** "2 h 5 m" style summary used on playlist headers. */
export function humanDuration(sec: number, h: string, m: string): string {
  const hours = Math.floor(sec / 3600); const mins = Math.round((sec % 3600) / 60)
  return hours ? `${hours} ${h} ${mins} ${m}` : `${Math.max(mins, 1)} ${m}`
}
