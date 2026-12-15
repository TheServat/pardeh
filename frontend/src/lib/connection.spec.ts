import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { toasts } from '../toasts'
import { backend, browserOnline, checkSite, siteVia, engineRecoveries, internet, internetRecoveries, isNetworkError, nextDelay, probe, reportBackendFail, reportBackendOk, reportInternetFault, resetConnection, site, startConnection } from './connection'

describe('connection status', () => {
  beforeEach(() => { resetConnection(); toasts.splice(0) })
  afterEach(() => { resetConnection(); vi.useRealTimers(); vi.unstubAllGlobals() })

  it('goes reconnecting after one failure, disconnected after two, connected again on success', () => {
    reportBackendFail(); expect(backend.value).toBe('reconnecting')
    reportBackendFail(); expect(backend.value).toBe('disconnected')
    reportBackendOk(); expect(backend.value).toBe('connected')
    expect(engineRecoveries.value).toBe(1)
  })
  it('never raises a toast for connection changes', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await probe(); await probe()
    expect(backend.value).toBe('disconnected')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true }))
    await probe()
    expect(backend.value).toBe('connected')
    expect(toasts).toHaveLength(0)
  })
  it('shows whether pisheyar.com is reachable, as the engine reports it', async () => {
    const f = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ reachable: true }) })
    vi.stubGlobal('fetch', f)
    await checkSite(true)
    expect(site.value).toBe('reachable')
    expect(f.mock.calls[0][0]).toBe('/api/system/oly?force=true')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ reachable: true, via: 'https://pisheyar.yaadestan.ir' }) }))
    await checkSite(true)
    expect(site.value).toBe('reachable'); expect(siteVia.value).toBe('https://pisheyar.yaadestan.ir')  // Cloudflare blocked: fallback
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ reachable: false }) }))
    await checkSite(true)
    expect(site.value).toBe('unreachable')
    expect(toasts).toHaveLength(0)
  })
  it('checks the site at most once a minute unless forced', async () => {
    const f = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ reachable: true }) })
    vi.stubGlobal('fetch', f)
    await checkSite(); await checkSite(); await checkSite()
    expect(f).toHaveBeenCalledTimes(1)
    await checkSite(true)
    expect(f).toHaveBeenCalledTimes(2)
  })
  it('an older engine without the check leaves the site unknown; an offline browser marks it unreachable without a request', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 404 }))
    await checkSite(true)
    expect(site.value).toBe('unknown')
    const f = vi.fn()
    vi.stubGlobal('fetch', f)
    browserOnline.value = false
    await checkSite(true)
    expect(site.value).toBe('unreachable')
    expect(f).not.toHaveBeenCalled()
  })
  it('a late site answer never overwrites a newer one', async () => {
    let release!: (v: unknown) => void
    const slow = new Promise((r) => { release = r })
    vi.stubGlobal('fetch', vi.fn().mockReturnValueOnce(slow).mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ reachable: true }) }))
    const first = checkSite(true); await checkSite(true)
    release({ ok: true, status: 200, json: async () => ({ reachable: false }) }); await first
    expect(site.value).toBe('reachable')
  })
  it('backs off with jitter and caps the delay', () => {
    const mid = () => 0.5  // jitter factor 1.0
    expect(nextDelay(0, mid)).toBe(20_000)
    expect([1, 2, 3, 4, 5, 6, 9].map((n) => nextDelay(n, mid))).toEqual([2000, 4000, 8000, 16000, 30000, 30000, 30000])
    expect(nextDelay(1, () => 0)).toBe(1500); expect(nextDelay(1, () => 1)).toBe(2500)
  })
  it('a late answer from an older probe never overwrites a newer one', async () => {
    let release!: (v: { ok: boolean }) => void
    const slow = new Promise<{ ok: boolean }>((r) => { release = r })
    const f = vi.fn().mockReturnValueOnce(slow).mockResolvedValueOnce({ ok: true })
    vi.stubGlobal('fetch', f)
    const first = probe(); await probe()          // second probe supersedes the first
    release({ ok: false }); await first
    expect(backend.value).toBe('connected')
  })
  it('pauses while the tab is hidden and resumes with a probe when it is visible', () => {
    vi.useFakeTimers()
    const f = vi.fn().mockResolvedValue({ ok: true }); vi.stubGlobal('fetch', f)
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => true })
    startConnection(); vi.advanceTimersByTime(120_000)
    expect(f).not.toHaveBeenCalled()
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => false })
    document.dispatchEvent(new Event('visibilitychange'))
    expect(f).toHaveBeenCalledTimes(1)
  })
  it('offline scenario: local engine stays green, internet is offline, recovery is signalled once', () => {
    window.dispatchEvent(new Event('offline')); startConnection()
    window.dispatchEvent(new Event('offline'))
    expect(backend.value).toBe('connected')
    reportInternetFault(); expect(internet.value).toBe('offline')
    window.dispatchEvent(new Event('online'))
    expect(internet.value).toBe('online'); expect(internetRecoveries.value).toBe(1)
  })
  it('tells network errors from server errors', () => {
    expect(isNetworkError(new TypeError('x'))).toBe(true)
    expect(isNetworkError(Object.assign(new Error('x'), { status: 500 }))).toBe(false)
  })
})
