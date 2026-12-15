import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { setLocale } from '../i18n'
import { createUpdater, type UpdateBackend, type UpdateBody, type UpdateSnapshot } from '../lib/updater'

const INFO = { version: '0.2.0', notes: 'Notes <b>x</b>', date: null }
let snap: UpdateSnapshot, seq = 0
const set = (s: UpdateBody) => { snap = { ...s, seq: ++seq } as UpdateSnapshot; return snap }
const backend: UpdateBackend = { state: async () => snap, check: async () => snap, download: vi.fn(async () => set({ phase: 'downloading', info: INFO, received: 5, total: 10 })), install: vi.fn(async () => set({ phase: 'installing', info: INFO })) }
const blockers = vi.fn<() => ('jobs' | 'playback')[]>(() => [])
const up = createUpdater(backend, { autoDownload: () => false, blockers: () => blockers() })
vi.mock('../lib/appUpdater', () => ({ get appUpdater() { return up } }))
import UpdateBanner from './UpdateBanner.vue'

beforeEach(async () => { vi.mocked(backend.download).mockClear(); vi.mocked(backend.install).mockClear(); blockers.mockReturnValue([]); setLocale('en'); up.cancelInstall(); up.dismissed.value = ''; set({ phase: 'idle' }); await up.sync() })

describe('UpdateBanner', () => {
  it('is hidden when there is nothing to do, and after a failed (offline) check', async () => {
    const w = mount(UpdateBanner); expect(w.find('[data-testid=update-banner]').exists()).toBe(false)
    set({ phase: 'failed', failure: { stage: 'check', kind: 'offline', message: 'x' }, info: null }); await up.sync(); await flushPromises()
    expect(w.find('[data-testid=update-banner]').exists()).toBe(false)
  })

  it('offers the found version with plain-text notes, and downloads on request', async () => {
    set({ phase: 'available', info: INFO }); await up.sync()
    const w = mount(UpdateBanner); await flushPromises()
    expect(w.text()).toContain('Version 0.2.0 is available')
    expect(w.find('.notes pre').text()).toBe('Notes <b>x</b>')            // text, never HTML
    await w.get('[data-testid=update-download]').trigger('click'); await flushPromises()
    expect(backend.download).toHaveBeenCalledTimes(1)
    expect(w.get('progress').attributes('value')).toBe('50')
  })

  it('restarts straight away when idle', async () => {
    set({ phase: 'ready', info: INFO }); await up.sync()
    const w = mount(UpdateBanner); await flushPromises()
    await w.get('[data-testid=update-restart]').trigger('click'); await flushPromises()
    expect(backend.install).toHaveBeenCalledTimes(1)
  })

  it('asks before interrupting running jobs or playback', async () => {
    blockers.mockReturnValue(['jobs'])
    set({ phase: 'ready', info: INFO }); await up.sync()
    const w = mount(UpdateBanner, { attachTo: document.body }); await flushPromises()
    await w.get('[data-testid=update-restart]').trigger('click'); await flushPromises()
    expect(backend.install).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('Some jobs are still running.')
    ;(document.querySelector('[data-testid=confirm-ok]') as HTMLElement).click(); await flushPromises()
    expect(backend.install).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('explains a failed download and says the current version is unchanged', async () => {
    set({ phase: 'failed', failure: { stage: 'download', kind: 'offline', message: 'x' }, info: INFO }); await up.sync()
    const w = mount(UpdateBanner); await flushPromises()
    expect(w.text()).toContain('current version is unchanged')
    expect(w.find('[data-testid=update-retry]').exists()).toBe(true)
  })

  it('says so when a signature check failed', async () => {
    set({ phase: 'failed', failure: { stage: 'download', kind: 'signature', message: 'x' }, info: INFO }); await up.sync()
    expect(mount(UpdateBanner).text()).toContain('could not be verified')
  })

  it('Later hides it', async () => {
    set({ phase: 'available', info: INFO }); await up.sync()
    const w = mount(UpdateBanner); await flushPromises()
    await w.get('[data-testid=update-later]').trigger('click'); await flushPromises()
    expect(w.find('[data-testid=update-banner]').exists()).toBe(false)
  })

  it('renders in Persian (RTL page) with the version filled in', async () => {
    setLocale('fa'); set({ phase: 'available', info: INFO }); await up.sync()
    expect(mount(UpdateBanner).text()).toContain('نسخهٔ 0.2.0 در دسترس است'); setLocale('en')
  })
})
