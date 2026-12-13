export interface PaletteItem { id: string; kind: 'video' | 'playlist' | 'command'; label: string; hint?: string; to?: string; run?: () => void }

const norm = (s: string) => s.toLowerCase().replace(/ي/g, 'ی').replace(/ك/g, 'ک')

/** 3 = starts with, 2 = contains, 1 = letters in order, 0 = no match. */
export function score(label: string, query: string): number {
  const l = norm(label); const q = norm(query.trim())
  if (!q) return 1
  if (l.startsWith(q)) return 3
  if (l.includes(q)) return 2
  let i = 0
  for (const ch of l) if (ch === q[i] && ++i === q.length) return 1
  return 0
}

/** Best matches first; stable for equal scores; commands win ties so "settings" finds the page before a video. */
export function rank(items: PaletteItem[], query: string, limit = 12): PaletteItem[] {
  const order = { command: 0, playlist: 1, video: 2 }
  return items
    .map((it, i) => ({ it, s: Math.max(score(it.label, query), it.hint ? score(it.hint, query) - 1 : 0), i }))
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s || order[a.it.kind] - order[b.it.kind] || a.i - b.i)
    .slice(0, limit).map((x) => x.it)
}
