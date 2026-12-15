import { describe, expect, it } from 'vitest'
import { trapTarget } from './dialog'

const els = ['a', 'b', 'c'].map(() => document.createElement('button'))
describe('trapTarget', () => {
  it('wraps forward from the last control', () => expect(trapTarget(els, els[2], false)).toBe(els[0]))
  it('wraps backward from the first control', () => expect(trapTarget(els, els[0], true)).toBe(els[2]))
  it('lets the browser move focus in the middle', () => { expect(trapTarget(els, els[1], false)).toBeNull(); expect(trapTarget(els, els[1], true)).toBeNull() })
  it('does nothing without controls', () => expect(trapTarget([], null, false)).toBeNull())
})
