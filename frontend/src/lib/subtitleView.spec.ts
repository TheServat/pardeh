import { describe, expect, it } from 'vitest'
import { clampPrefs, defaultPrefs, visibleLines } from './subtitleView'

const fa = [{ start: 0, end: 5, text: 'سلام دنیا' }]
const en = [{ start: 0, end: 5, text: 'Hello world' }]

describe('visibleLines (dual subtitles)', () => {
  it('shows both languages, Persian first and RTL', () => {
    const l = visibleLines(fa, en, 1, defaultPrefs())
    expect(l.map((x) => [x.lang, x.dir])).toEqual([['fa', 'rtl'], ['en', 'ltr']])
  })
  it('respects the toggles', () => {
    expect(visibleLines(fa, en, 1, { ...defaultPrefs(), showFa: false }).map((x) => x.lang)).toEqual(['en'])
    expect(visibleLines(fa, en, 1, { ...defaultPrefs(), showEn: false }).map((x) => x.lang)).toEqual(['fa'])
    expect(visibleLines(fa, en, 1, { ...defaultPrefs(), showEn: false, showFa: false })).toEqual([])
  })
  it('can put English first and shows nothing outside the cue', () => {
    expect(visibleLines(fa, en, 1, { ...defaultPrefs(), faFirst: false })[0].lang).toBe('en')
    expect(visibleLines(fa, en, 9, defaultPrefs())).toEqual([])
  })
})

describe('clampPrefs', () => {
  it('sanitises stored preferences', () => {
    expect(clampPrefs({ size: 9999, bottom: -5, showFa: 'x' as never })).toEqual({ ...defaultPrefs(), size: 250, bottom: 0 })
    expect(clampPrefs({ size: NaN }).size).toBe(100)
  })
})
