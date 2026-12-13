import { describe, expect, it } from 'vitest'
import { hitText, latest, searchable, watchLink } from './search'

describe('search helpers', () => {
  it('requires two characters', () => { expect(searchable(' a ')).toBe(false); expect(searchable('ab')).toBe(true) })
  it('links to the watch page at the whole second', () => {
    expect(watchLink(7, 12.9)).toEqual({ path: '/watch/7', query: { t: '12' } })
  })
  it('joins segments', () => { expect(hitText({ lang: 'en', start: 0, segments: [{ text: 'a ', hit: false }, { text: 'b', hit: true }] })).toBe('a b') })
  it('drops results of superseded requests', () => {
    const l = latest()
    const first = l.begin(); const second = l.begin()
    expect(first.signal.aborted).toBe(true)
    expect(first.current()).toBe(false)
    expect(second.current()).toBe(true)
    l.cancel()
    expect(second.current()).toBe(false)
  })
})
