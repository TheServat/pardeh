import { describe, expect, it, vi } from 'vitest'
import { seekPlayer, timestampFromEvent } from './seek'

describe('seekPlayer', () => {
  it('sets currentTime on the page video and plays', () => {
    const root = document.createElement('div')
    const v = document.createElement('video'); v.play = vi.fn(() => Promise.resolve())
    root.appendChild(v)
    expect(seekPlayer(42, root)).toBe(true)
    expect(v.currentTime).toBe(42)
    expect(v.play).toHaveBeenCalled()
  })
  it('does nothing without a video or with a bad time', () => {
    expect(seekPlayer(5, document.createElement('div'))).toBe(false)
    const root = document.createElement('div'); root.appendChild(document.createElement('video'))
    expect(seekPlayer(-1, root)).toBe(false)
    expect(seekPlayer(NaN, root)).toBe(false)
  })
})

describe('timestampFromEvent', () => {
  it('reads data-t from a clicked anchor and prevents navigation', () => {
    const a = document.createElement('a'); a.className = 'ts'; a.dataset.t = '195'
    const e = new MouseEvent('click', { bubbles: true, cancelable: true })
    a.dispatchEvent(e)
    Object.defineProperty(e, 'target', { value: a })
    expect(timestampFromEvent(e)).toBe(195)
    expect(e.defaultPrevented).toBe(true)
  })
  it('ignores other clicks', () => {
    const e = new MouseEvent('click'); Object.defineProperty(e, 'target', { value: document.createElement('span') })
    expect(timestampFromEvent(e)).toBeNull()
  })
})
