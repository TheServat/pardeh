import { describe, expect, it } from 'vitest'
import { pickAll, togglePick } from './selection'

describe('selection', () => {
  it('toggles without mutating the input', () => {
    const a = new Set([1]); const b = togglePick(a, 2)
    expect([...a]).toEqual([1]); expect([...b]).toEqual([1, 2]); expect([...togglePick(b, 1)]).toEqual([2])
  })
  it('selects every id once', () => expect(pickAll([3, 3, 4]).size).toBe(2))
})
