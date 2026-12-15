import { describe, expect, it } from 'vitest'

import { abLoop, abPress, AB_EMPTY } from './loop'
describe('A-B section', () => {
  it('sets A, then B, then clears', () => {
    const a = abPress(AB_EMPTY, 10)
    expect(abLoop(a)).toBeNull()
    const b = abPress(a, 20)
    expect(abLoop(b)).toEqual({ start: 10, end: 20 })
    expect(abPress(b, 25)).toEqual(AB_EMPTY)
  })
  it('restarts A when B would not come after it', () => { expect(abPress({ a: 10, b: null }, 10.2)).toEqual({ a: 10.2, b: null }) })
})
