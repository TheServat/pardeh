import { describe, expect, it } from 'vitest'
import { springEasing, springSamples } from './spring'

describe('spring easing', () => {
  it('starts at 0, ends at 1 and overshoots when underdamped', () => {
    const s = springSamples(170, 11, 30)
    expect(s[0]).toBe(0); expect(s[s.length - 1]).toBe(1)
    expect(Math.max(...s)).toBeGreaterThan(1.02)
    expect(Math.max(...s)).toBeLessThan(1.4)
  })
  it('does not overshoot when overdamped', () => {
    expect(Math.max(...springSamples(100, 40, 20))).toBeLessThanOrEqual(1.0001)
  })
  it('produces a CSS linear() string', () => {
    expect(springEasing(170, 11, 5)).toMatch(/^linear\(0\.000, .*1\.000\)$/)
  })
})
