import { describe, expect, it } from 'vitest'
import { averageColor, easeColor } from './ambient'
import { autoPauseStep, currentCue, loopSeek } from './loop'
import { formatOffset, shiftCues, stepOffset } from './offset'
import { rank, score, type PaletteItem } from './palette'
import { tileStyle } from './sprite'
import { buildRows, filterRows, rowAt, shouldFollow } from './transcript'
import { plain, tokenize } from './words'

const en = [{ start: 0, end: 2, text: 'Hello there' }, { start: 2, end: 4, text: 'How are you' }, { start: 6, end: 8, text: "Don't panic" }]
const fa = [{ start: 0.1, end: 1.9, text: 'سلام' }, { start: 2.2, end: 3, text: 'حال' }, { start: 3, end: 3.9, text: 'شما چطورید' }, { start: 5, end: 5.5, text: 'نزدیک' }]

describe('transcript rows', () => {
  it('joins Persian cues to the English cue they overlap, else the nearest', () => {
    const rows = buildRows(en, fa)
    expect(rows.map((r) => r.faIndexes)).toEqual([[0], [1, 2], [3]])
    expect(rows[1].fa).toBe('حال\nشما چطورید')
  })
  it('falls back to Persian-only rows', () => {
    const rows = buildRows([], fa)
    expect(rows).toHaveLength(4)
    expect(rows[0]).toMatchObject({ fa: 'سلام', faIndexes: [0] })
    expect(rows[0].en).toBeUndefined()
  })
  it('finds the current row and filters by text in both languages', () => {
    const rows = buildRows(en, fa)
    expect([rowAt(rows, -1), rowAt(rows, 0), rowAt(rows, 3), rowAt(rows, 5), rowAt(rows, 99)]).toEqual([-1, 0, 1, 1, 2])
    expect(filterRows(rows, 'ARE').map((r) => r.key)).toEqual([1])
    expect(filterRows(rows, 'نزدیک').map((r) => r.key)).toEqual([2])
    expect(filterRows(rows, '  ')).toBe(rows)
  })
  it('stops following while the user scrolls', () => {
    expect(shouldFollow(1000, 5000)).toBe(false)
    expect(shouldFollow(5000, 5000)).toBe(true)
  })
})

describe('words', () => {
  it('tokenizes English into clickable words and keeps the rest', () => {
    expect(tokenize("Don't panic, ok?").map((t) => [t.text, t.word])).toEqual([["Don't", "Don't"], [' ', null], ['panic', 'panic'], [', ', null], ['ok', 'ok'], ['?', null]])
    expect(tokenize('42 - x').filter((t) => t.word).map((t) => t.word)).toEqual(['x'])
    expect(tokenize('').length).toBe(0)
  })
  it('strips bidi isolates', () => expect(plain('⁦abc⁩')).toBe('abc'))
})

describe('loop and auto-pause', () => {
  it('prefers the English cue for the current line', () => {
    expect(currentCue(en, fa, 1)?.text).toBe('Hello there')
    expect(currentCue([], fa, 5.2)?.text).toBe('نزدیک')
    expect(currentCue(en, fa, 5.8)).toBeNull()
  })
  it('loops back at the end or when seeked away', () => {
    const l = { start: 2, end: 4 }
    expect(loopSeek(l, 3)).toBeNull()
    expect(loopSeek(l, 3.98)).toBe(2)
    expect(loopSeek(l, 9)).toBe(2)
    expect(loopSeek(l, 0)).toBe(2)
    expect(loopSeek(null, 9)).toBeNull()
  })
  it('pauses once at the end of the armed cue and never on a far seek', () => {
    let s = { armed: null as typeof en[0] | null }
    let r = autoPauseStep(s, en[0], 1, true); s = r.state
    expect(r.pause).toBe(false)
    r = autoPauseStep(s, en[0], 1.97, true); s = r.state
    expect(r.pause).toBe(true); expect(s.armed).toBeNull()
    r = autoPauseStep(s, null, 2, true)  // resumed in a gap: nothing armed, no repeat pause
    expect(r.pause).toBe(false)
    s = { armed: en[0] }
    r = autoPauseStep(s, en[2], 7, true)  // user seeked far ahead
    expect(r.pause).toBe(false); expect(r.state.armed).toBe(en[2])
    expect(autoPauseStep({ armed: en[0] }, en[0], 1.99, false)).toEqual({ state: { armed: null }, pause: false })
  })
})

describe('offset', () => {
  it('shifts cues without going below zero and keeps order', () => {
    expect(shiftCues(en, 0)).toBe(en)
    expect(shiftCues(en, -1).map((c) => [c.start, c.end])).toEqual([[0, 1], [1, 3], [5, 7]])
    expect(shiftCues(en, 0.5)[0]).toMatchObject({ start: 0.5, end: 2.5, text: 'Hello there' })
  })
  it('steps in exact 0.1 increments within the limit', () => {
    let v = 0
    for (let i = 0; i < 3; i++) v = stepOffset(v, 1)
    expect(v).toBe(0.3)
    expect(stepOffset(0.1, -1)).toBe(0)
    expect(Object.is(stepOffset(0.1, -1), 0)).toBe(true)
    expect(stepOffset(120, 1)).toBe(120)
    expect(formatOffset(0.3)).toBe('+0.3s'); expect(formatOffset(-1.5)).toBe('-1.5s')
  })
})

describe('ambient colour', () => {
  it('averages RGBA pixels and eases towards a target', () => {
    expect(averageColor(new Uint8ClampedArray([255, 0, 0, 255, 0, 0, 0, 255]))).toEqual([128, 0, 0])
    expect(averageColor([])).toEqual([20, 19, 26])
    expect(easeColor([0, 0, 0], [100, 50, 10], 0.5)).toEqual([50, 25, 5])
  })
})

describe('sprite tiles', () => {
  const s = { status: 'ready' as const, url: '/s.jpg', interval: 5, count: 25, cols: 10, rows: 3, tile_w: 160, tile_h: 90 }
  it('picks the tile for a time', () => {
    expect(tileStyle(s, 0)?.backgroundPosition).toBe('-0px -0px')
    expect(tileStyle(s, 52)?.backgroundPosition).toBe('-0px -90px')
    expect(tileStyle(s, 9999)?.backgroundPosition).toBe('-640px -180px')
    expect(tileStyle(s, 1)?.backgroundSize).toBe('1600px 270px')
  })
  it('gives nothing until ready', () => expect(tileStyle({ status: 'pending' }, 1)).toBeNull())
})

describe('command palette ranking', () => {
  const items: PaletteItem[] = [
    { id: 'v1', kind: 'video', label: 'Learn Python fast' }, { id: 'c1', kind: 'command', label: 'Settings' },
    { id: 'p1', kind: 'playlist', label: 'Python course' }, { id: 'v2', kind: 'video', label: 'كتاب فارسی' },
  ]
  it('scores prefix above substring above subsequence', () => {
    expect([score('Settings', 'set'), score('Learn Python', 'python'), score('Settings', 'stg'), score('Settings', 'xyz')]).toEqual([3, 2, 1, 0])
  })
  it('ranks, filters and normalises Arabic letters', () => {
    expect(rank(items, 'pyth').map((i) => i.id)).toEqual(['p1', 'v1'])
    expect(rank(items, 'کتاب').map((i) => i.id)).toEqual(['v2'])
    expect(rank(items, '', 2)).toHaveLength(2)
    expect(rank(items, 'zzz')).toEqual([])
  })
})
