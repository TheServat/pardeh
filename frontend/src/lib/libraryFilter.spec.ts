import { describe, expect, it } from 'vitest'
import { EMPTY_FILTERS, filtersToQuery, matchesFilters, parseFilters } from './libraryFilter'

const v = (o: Partial<{ id: number; duration: number; position: number; watched_at: number | null; langs: string[] }> = {}) =>
  ({ id: o.id ?? 1, duration: o.duration ?? 600, position: o.position ?? 0, watched_at: o.watched_at ?? null, subtitles: (o.langs ?? ['en']).map((lang) => ({ lang })) })
const f = (p: Partial<typeof EMPTY_FILTERS>) => ({ ...EMPTY_FILTERS, ...p })

describe('library filters', () => {
  it('splits unwatched, in progress and watched', () => {
    const fresh = v(); const started = v({ position: 120 }); const done = v({ watched_at: 5, position: 590 })
    const status = (s: 'unwatched' | 'progress' | 'watched') => [fresh, started, done].filter((x) => matchesFilters(x, f({ status: s }), {})).map((x) => x === fresh ? 'fresh' : x === started ? 'started' : 'done')
    expect(status('unwatched')).toEqual(['fresh'])
    expect(status('progress')).toEqual(['started'])
    expect(status('watched')).toEqual(['done'])
  })
  it('filters by duration, Persian subtitles and comprehension', () => {
    expect(matchesFilters(v({ duration: 1199 }), f({ short: true }), {})).toBe(true)
    expect(matchesFilters(v({ duration: 1200 }), f({ short: true }), {})).toBe(false)
    expect(matchesFilters(v({ duration: 0 }), f({ short: true }), {})).toBe(false)
    expect(matchesFilters(v({ langs: ['en'] }), f({ fa: true }), {})).toBe(false)
    expect(matchesFilters(v({ langs: ['en', 'fa-yt'] }), f({ fa: true }), {})).toBe(true)
    expect(matchesFilters(v({ id: 7 }), f({ comp: 70 }), { 7: 70 })).toBe(true)
    expect(matchesFilters(v({ id: 7 }), f({ comp: 70 }), { 7: 69 })).toBe(false)
    expect(matchesFilters(v({ id: 7 }), f({ comp: 70 }), {})).toBe(false)
  })
  it('round-trips through the URL query and ignores junk', () => {
    const state = f({ q: 'cats', status: 'progress', short: true, fa: true, comp: 90, sort: 'comprehension-high' })
    expect(parseFilters(filtersToQuery(state))).toEqual(state)
    expect(filtersToQuery(EMPTY_FILTERS)).toEqual({})
    expect(parseFilters({ status: 'evil', comp: '13', sort: 'x', short: 'yes' })).toEqual(EMPTY_FILTERS)
    expect(parseFilters({ q: ['a', 'b'] }).q).toBe('a')
  })
})
