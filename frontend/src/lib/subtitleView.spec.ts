import { describe, expect, it } from 'vitest'
import { clampPrefs, defaultPrefs, flatten, isolateLtr, modeFlags, subMode, visibleLines } from './subtitleView'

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

describe('Persian lines with English inside', () => {
  it('isolates Latin and math runs so their order survives right-to-left layout', () => {
    expect(isolateLtr('مجموع نورون w1 x1 + w2x2 + b است.')).toBe('مجموع نورون ⁦w1 x1 + w2x2 + b⁩ است.')
    expect(isolateLtr('تابع relu نام دارد')).toBe('تابع ⁦relu⁩ نام دارد')
    expect(isolateLtr('عدد 2.04 است')).toBe('عدد 2.04 است') // plain numbers already behave
  })
  it('joins the stored line split into one paragraph', () => {
    expect(flatten('دو ورودی را x1\nو x2 می نامیم')).toBe('دو ورودی را x1 و x2 می نامیم')
  })
})

describe('subtitle modes and look', () => {
  it('maps the toggles to a mode and back', () => {
    for (const m of ['dual', 'en', 'fa', 'off'] as const) expect(subMode(modeFlags(m))).toBe(m)
  })
  it('keeps only known looks', () => {
    expect(clampPrefs({ look: 'shadow' }).look).toBe('shadow')
    expect(clampPrefs({ look: 'neon' as never }).look).toBe('box')
  })
})
