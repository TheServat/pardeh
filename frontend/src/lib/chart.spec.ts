import { describe, expect, it } from 'vitest'
import { barGeometry, formatDuration } from './chart'

describe('barGeometry', () => {
  it('scales to the maximum and keeps zero bars flat', () => {
    const { bars, max } = barGeometry([0, 5, 10], 300, 100, false)
    expect(max).toBe(10)
    expect(bars.map((b) => b.h)).toEqual([0, 50, 100])
    expect(bars[2].y).toBe(0)
    expect(bars[0].x).toBeLessThan(bars[1].x)
  })
  it('mirrors the time axis in right-to-left layouts', () => {
    const ltr = barGeometry([1, 2, 3], 300, 90, false).bars
    const rtl = barGeometry([1, 2, 3], 300, 90, true).bars
    expect(rtl[0].x).toBe(ltr[2].x)  // the oldest day is at the far end, the newest at the start
    expect(rtl[2].x).toBe(ltr[0].x)
  })
  it('handles empty and all-zero data', () => {
    expect(barGeometry([], 300, 100, false).bars).toEqual([])
    expect(barGeometry([0, 0], 300, 100, false).bars.every((b) => b.h === 0)).toBe(true)
  })
  it('formats durations', () => { expect(formatDuration(95)).toBe('2m'); expect(formatDuration(5400)).toBe('1h 30m') })
})
