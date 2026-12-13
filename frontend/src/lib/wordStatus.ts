export type WordState = 'new' | 'learning' | 'known'

/** Same normalisation the server uses for its token keys: lower-case, typographic apostrophe folded. */
export const statusKey = (word: string): string => word.toLowerCase().replace(/’/g, "'")

export function statusOf(statuses: Record<string, string> | undefined, word: string): WordState {
  const s = statuses?.[statusKey(word)]
  return s === 'known' || s === 'learning' ? s : 'new'
}

export interface LibraryItem { id: number }
export type SortKey = 'newest' | 'comprehension-high' | 'comprehension-low'

/** Sort by comprehension (videos without a score go last); `newest` keeps the server order. */
export function sortByComprehension<T extends LibraryItem>(videos: T[], sort: SortKey, scores: Record<number, number | null>): T[] {
  if (sort === 'newest') return videos
  const dir = sort === 'comprehension-high' ? -1 : 1
  const val = (v: T) => scores[v.id]
  return [...videos].sort((a, b) => {
    const x = val(a); const y = val(b)
    if (x == null && y == null) return 0
    if (x == null) return 1
    if (y == null) return -1
    return (x - y) * dir
  })
}
