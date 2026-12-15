import { describe, expect, it } from 'vitest'
import { activeCues, formatTime, parseCues, parseTimestamp } from './cues'

const VTT = `WEBVTT

NOTE a comment

1
00:00:01.000 --> 00:00:03.500 align:start
Hello <c.x>world</c>

00:00:03.500 --> 00:00:05.000
Second
line

bad --> nope
junk
`

describe('parseCues', () => {
  it('parses vtt with ids, notes, settings and tags', () => {
    const cues = parseCues(VTT)
    expect(cues).toEqual([
      { start: 1, end: 3.5, text: 'Hello world' },
      { start: 3.5, end: 5, text: 'Second\nline' },
    ])
  })
  it('parses srt with comma timestamps and CRLF', () => {
    expect(parseCues('1\r\n00:00:01,250 --> 00:00:02,000\r\nHi\r\n')).toEqual([{ start: 1.25, end: 2, text: 'Hi' }])
  })
  it('handles hours and rejects bad timestamps', () => {
    expect(parseTimestamp('01:00:00.000')).toBe(3600)
    expect(parseTimestamp('x')).toBeNaN()
  })
})

describe('activeCues', () => {
  const cues = parseCues(VTT)
  it('finds the cue covering t', () => {
    expect(activeCues(cues, 2).map((c) => c.text)).toEqual(['Hello world'])
    expect(activeCues(cues, 3.5).map((c) => c.text)).toEqual(['Second\nline'])
  })
  it('returns nothing before, between and after', () => {
    expect(activeCues(cues, 0.5)).toEqual([])
    expect(activeCues(cues, 9)).toEqual([])
  })
  it('supports overlapping cues', () => {
    const o = [{ start: 0, end: 10, text: 'a' }, { start: 2, end: 4, text: 'b' }]
    expect(activeCues(o, 3).map((c) => c.text)).toEqual(['a', 'b'])
  })
})

describe('formatTime', () => {
  it('formats', () => {
    expect(formatTime(65)).toBe('1:05')
    expect(formatTime(3725)).toBe('1:02:05')
    expect(formatTime(NaN)).toBe('0:00')
  })
})

describe('cueJump', () => {
  const cs = [{ start: 0, end: 2, text: 'a' }, { start: 3, end: 5, text: 'b' }, { start: 6, end: 8, text: 'c' }]
  it('finds the next and previous line', async () => {
    const { cueJump } = await import('./cues')
    expect(cueJump(cs, 3.5, 1)).toBe(6)
    expect(cueJump(cs, 7, 1)).toBeNull()
    expect(cueJump(cs, 3.2, -1)).toBe(0) // still inside line b: previous goes to a
    expect(cueJump(cs, 4.5, -1)).toBe(3)
    expect(cueJump(cs, 0.2, -1)).toBeNull()
  })
})
