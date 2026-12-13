import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from './api'
import { describeError, dismiss, guard, notify, toastError, toasts } from './toasts'

beforeEach(() => { toasts.splice(0) })

describe('toasts', () => {
  it('turns API errors into friendly text with raw details', () => {
    expect(describeError(new ApiError(403, 'needs_cookies')).text).toContain('یوتیوب')
    expect(describeError(new ApiError(507, 'Not enough disk space')).detail).toBe('Not enough disk space')
    expect(describeError(new TypeError('Failed to fetch')).detail).toBe('Failed to fetch')
    expect(describeError(new ApiError(422, 'Only http(s) URLs are accepted')).text).toBe('Only http(s) URLs are accepted')
  })
  it('keeps errors until dismissed, auto-dismisses info, and collapses duplicates', () => {
    vi.useFakeTimers()
    notify('info', 'a'); notify('info', 'a'); const e = notify('error', 'b')
    expect(toasts).toHaveLength(2)
    vi.advanceTimersByTime(5000)
    expect(toasts.map((x) => x.text)).toEqual(['b'])
    dismiss(e); expect(toasts).toHaveLength(0)
    vi.useRealTimers()
  })
  it('ignores aborted requests', () => {
    const e = new Error('x'); e.name = 'AbortError'
    toastError(e); expect(toasts).toHaveLength(0)
  })
  it('guard reports failures as toasts with a retry that re-runs the action', async () => {
    let n = 0
    await guard(async () => { n++; if (n === 1) throw new ApiError(500, 'boom') })
    expect(toasts[0].kind).toBe('error'); expect(toasts[0].retry).toBeTypeOf('function')
    toasts[0].retry!(); await Promise.resolve(); await Promise.resolve()
    expect(n).toBe(2)
  })
})
