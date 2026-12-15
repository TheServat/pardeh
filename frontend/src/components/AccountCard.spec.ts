import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { HubStatus } from '../types'

const hubStatus = vi.fn(), hubSignin = vi.fn(), hubSignout = vi.fn(), hubSync = vi.fn(), hubOpenSignin = vi.fn(), hubCancelSignin = vi.fn()
vi.mock('../api', () => ({
  ApiError: class extends Error { constructor(public status: number, m = '') { super(m) } },
  api: { hubStatus: (...a: unknown[]) => hubStatus(...a), hubSignin: () => hubSignin(), hubSignout: () => hubSignout(), hubSync: () => hubSync(), hubOpenSignin: () => hubOpenSignin(), hubCancelSignin: () => hubCancelSignin() },
}))
import AccountCard from './AccountCard.vue'
import { toasts } from '../toasts'
import { setLocale } from '../i18n'

const S = (over: Partial<HubStatus> = {}): HubStatus => ({
  servers: ['https://pisheyar.com', 'https://pisheyar.yaadestan.ir'], reachable: true, via: 'https://pisheyar.com', signed_in: false, account: null, auth_error: null,
  signin: { phase: 'idle', user_code: null, verification_uri: null, expires_at: null },
  sync: { enabled: true, state: 'idle', last_sync_at: null, pending: 0, error: null, quota: null }, ...over,
})
const signedIn = (sync: Partial<HubStatus['sync']> = {}): HubStatus => S({
  signed_in: true, account: { id: 1, name: 'Sajjad', email: 's@example.com', role: 'user' }, sync: { ...S().sync, last_sync_at: Date.now() / 1000 - 180, ...sync },
})
const settings = () => ({ hub_sync: true, share_subtitles: true, hub_community: true })
const mountCard = () => mount(AccountCard, { props: { settings: settings() }, global: { stubs: { Teleport: true } } })

beforeEach(() => { setLocale('en'); vi.useFakeTimers(); [hubStatus, hubSignin, hubSignout, hubSync, hubOpenSignin, hubCancelSignin].forEach((f) => f.mockReset()); toasts.length = 0 })
afterEach(() => { vi.useRealTimers() })

describe('AccountCard', () => {
  it('signed out: shows the privacy text and a sign-in button that starts the flow', async () => {
    hubStatus.mockResolvedValue(S()); hubSignin.mockResolvedValue({ phase: 'pending' })
    const w = mountCard(); await flushPromises()
    expect(w.get('[data-testid=hub-privacy]').text()).toMatch(/private/i)
    await w.get('[data-testid=hub-signin]').trigger('click'); await flushPromises()
    expect(hubSignin).toHaveBeenCalledTimes(1)
    w.unmount()
  })
  it('pending: shows the code left-to-right and polls every 2 s until approved', async () => {
    hubStatus.mockResolvedValue(S({ signin: { phase: 'pending', user_code: 'BCDF-2345', verification_uri: 'https://pisheyar.com/device', expires_at: 0 } }))
    const w = mountCard(); await flushPromises()
    expect(w.get('[data-testid=hub-code]').text()).toBe('BCDF-2345'); expect(w.get('[data-testid=hub-code]').attributes('dir')).toBe('ltr')
    const calls = hubStatus.mock.calls.length
    hubStatus.mockResolvedValue(signedIn())
    await vi.advanceTimersByTimeAsync(2100)
    expect(hubStatus.mock.calls.length).toBe(calls + 1)
    expect(w.find('[data-testid=hub-pending]').exists()).toBe(false); expect(w.get('[data-testid=hub-name]').text()).toBe('Sajjad')
    w.unmount()
  })
  it('stops polling after unmount', async () => {
    hubStatus.mockResolvedValue(S({ signin: { phase: 'pending', user_code: 'A', verification_uri: null, expires_at: 0 } }))
    const w = mountCard(); await flushPromises(); w.unmount()
    const n = hubStatus.mock.calls.length; await vi.advanceTimersByTimeAsync(10000)
    expect(hubStatus.mock.calls.length).toBe(n)
  })
  it('signed in: account, last sync, pending count and the three switches', async () => {
    hubStatus.mockResolvedValue(signedIn({ pending: 4 }))
    const w = mountCard(); await flushPromises()
    expect(w.text()).toContain('s@example.com'); expect(w.get('[data-testid=hub-sync-line]').text()).toContain('Last synced')
    expect(w.get('[data-testid=hub-last]').text()).toMatch(/minutes? ago|دقیقه/)
    expect(w.get('[data-testid=hub-pending-count]').text()).toContain('4')
    for (const id of ['sw-sync', 'sw-share', 'sw-community']) expect((w.get(`[data-testid=${id}]`).element as HTMLInputElement).checked).toBe(true)
    w.unmount()
  })
  it('a sync error is inline text with a retry button, never a toast', async () => {
    hubStatus.mockResolvedValue(signedIn({ state: 'error', error: 'hub_quota' })); hubSync.mockResolvedValue(undefined)
    const w = mountCard(); await flushPromises()
    expect(w.get('[data-testid=hub-sync-error]').text()).toMatch(/storage is full|پر است/)
    expect(toasts).toHaveLength(0)
    await w.get('[data-testid=hub-syncnow]').trigger('click'); await flushPromises()
    expect(hubSync).toHaveBeenCalledTimes(1)
    w.unmount()
  })
  it('offline note and the direct-route hint', async () => {
    hubStatus.mockResolvedValue({ ...signedIn({ state: 'offline' }), via: 'https://pisheyar.yaadestan.ir' })
    const w = mountCard(); await flushPromises()
    expect(w.get('[data-testid=hub-sync-line]').text()).toMatch(/offline|قطع/); expect(w.text()).toContain('pisheyar.yaadestan.ir')
    w.unmount()
  })
  it('expired session: explains and offers to sign in again', async () => {
    hubStatus.mockResolvedValue(S({ auth_error: 'expired' }))
    const w = mountCard(); await flushPromises()
    expect(w.get('[data-testid=hub-note]').text()).toMatch(/session|نشست/); expect(w.get('[data-testid=hub-signin]').text()).toMatch(/again|دوباره/)
    w.unmount()
  })
  it('sign out asks for confirmation first', async () => {
    hubStatus.mockResolvedValue(signedIn()); hubSignout.mockResolvedValue(undefined)
    const w = mountCard(); await flushPromises()
    await w.get('[data-testid=hub-signout]').trigger('click'); await flushPromises()
    expect(hubSignout).not.toHaveBeenCalled()
    await w.get('[data-testid=confirm-ok]').trigger('click'); await flushPromises()
    expect(hubSignout).toHaveBeenCalledTimes(1)
    w.unmount()
  })
  it('ignores a double click on sign in (single flight)', async () => {
    hubStatus.mockResolvedValue(S()); let release!: () => void
    hubSignin.mockImplementation(() => new Promise<void>((r) => { release = r }))
    const w = mountCard(); await flushPromises()
    const b = w.get('[data-testid=hub-signin]'); await b.trigger('click'); await b.trigger('click')
    expect(hubSignin).toHaveBeenCalledTimes(1); release(); await flushPromises(); w.unmount()
  })
})
