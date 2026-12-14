import type { LocationQuery } from 'vue-router'
import type { SortKey } from './wordStatus'

export type WatchFilter = '' | 'unwatched' | 'progress' | 'watched'
export const SHORT_SECONDS = 20 * 60
export const COMP_STEPS = [50, 70, 90] as const

export interface LibraryFilters {
  q: string; category: string; tag: string; sort: SortKey
  status: WatchFilter; short: boolean; fa: boolean; comp: number
}
export const EMPTY_FILTERS: LibraryFilters = { q: '', category: '', tag: '', sort: 'newest', status: '', short: false, fa: false, comp: 0 }

interface Filterable {
  id: number; duration: number; position: number; watched_at?: number | null; subtitles: { lang: string }[]
}

/** "In progress" = started (more than 5 s in) and not yet watched; matches the continue-watching shelf. */
export const isInProgress = (v: Filterable): boolean => !v.watched_at && v.position > 5

export function matchesFilters(v: Filterable, f: LibraryFilters, scores: Record<number, number | null>): boolean {
  if (f.status === 'unwatched' && (v.watched_at || isInProgress(v))) return false
  if (f.status === 'progress' && !isInProgress(v)) return false
  if (f.status === 'watched' && !v.watched_at) return false
  if (f.short && !(v.duration > 0 && v.duration < SHORT_SECONDS)) return false
  if (f.fa && !v.subtitles.some((s) => s.lang === 'fa' || s.lang === 'fa-yt')) return false
  if (f.comp > 0) { const c = scores[v.id]; if (c == null || c < f.comp) return false }
  return true
}

const one = (v: LocationQuery[string]): string => (Array.isArray(v) ? v[0] : v) ?? ''
const SORTS: SortKey[] = ['newest', 'comprehension-high', 'comprehension-low']
const STATUSES: WatchFilter[] = ['unwatched', 'progress', 'watched']

/** The URL is untrusted input: unknown values fall back to "no filter". */
export function parseFilters(query: LocationQuery): LibraryFilters {
  const sort = one(query.sort) as SortKey
  const status = one(query.status) as WatchFilter
  const comp = Number(one(query.comp))
  return {
    q: one(query.q).slice(0, 200), category: one(query.category).slice(0, 80), tag: one(query.tag).slice(0, 80),
    sort: SORTS.includes(sort) ? sort : 'newest', status: STATUSES.includes(status) ? status : '',
    short: one(query.short) === '1', fa: one(query.fa) === '1', comp: (COMP_STEPS as readonly number[]).includes(comp) ? comp : 0,
  }
}

/** Only non-default values are written, so the plain library URL stays clean. */
export function filtersToQuery(f: LibraryFilters): Record<string, string> {
  const out: Record<string, string> = {}
  if (f.q) out.q = f.q
  if (f.category) out.category = f.category
  if (f.tag) out.tag = f.tag
  if (f.sort !== 'newest') out.sort = f.sort
  if (f.status) out.status = f.status
  if (f.short) out.short = '1'
  if (f.fa) out.fa = '1'
  if (f.comp) out.comp = String(f.comp)
  return out
}

export const sameFilters = (a: LibraryFilters, b: LibraryFilters): boolean => JSON.stringify(filtersToQuery(a)) === JSON.stringify(filtersToQuery(b))
export const hasLocalFilters = (f: LibraryFilters): boolean => !!(f.status || f.short || f.fa || f.comp)
