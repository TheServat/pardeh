import { beforeEach, describe, expect, it, vi } from 'vitest'

const enter = vi.fn()
let fail = false
// The rejection is produced outside a vi.fn() so the mock tracker does not see it as unhandled.
vi.mock('../api', () => ({ api: { enterLan: async (t: string) => { enter(t); if (fail) throw new Error('401') } } }))
import { consumeLanToken } from './lan'

const loc = (hash: string) => ({ hash, pathname: '/', search: '' }) as Location
beforeEach(() => { enter.mockReset(); fail = false })

describe('consumeLanToken', () => {
  it('exchanges the fragment token, strips it from the URL and returns true', async () => {
    const hist = { replaceState: vi.fn() } as unknown as History
    expect(await consumeLanToken(loc('#lan=abc%2B123'), hist)).toBe(true)
    expect(enter).toHaveBeenCalledWith('abc+123')
    expect(hist.replaceState).toHaveBeenCalledWith(null, '', '/')
  })
  it('strips the fragment even when the exchange fails', async () => {
    fail = true
    const hist = { replaceState: vi.fn() } as unknown as History
    expect(await consumeLanToken(loc('#lan=bad'), hist)).toBe(false)
    expect(hist.replaceState).toHaveBeenCalled()
  })
  it('ignores pages without a token', async () => {
    expect(await consumeLanToken(loc(''), { replaceState: vi.fn() } as unknown as History)).toBe(false)
    expect(enter).not.toHaveBeenCalled()
  })
})
