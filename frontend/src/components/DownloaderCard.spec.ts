import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DownloaderStatus } from '../types'

const m = { status: vi.fn(), check: vi.fn(), update: vi.fn(), revert: vi.fn() }
vi.mock('../api', () => ({ api: {
  downloader: (...a: unknown[]) => m.status(...a), checkDownloader: (...a: unknown[]) => m.check(...a),
  updateDownloader: (...a: unknown[]) => m.update(...a), revertDownloader: (...a: unknown[]) => m.revert(...a),
} }))
import { setLocale } from '../i18n'
import DownloaderCard from './DownloaderCard.vue'

const base: DownloaderStatus = { mode: 'wheel', installed: '2026.12.12', bundled: '2026.12.12', source: 'bundled', pending: '', latest: '', checked_at: null,
  check_error: '', update_available: false, bad: null, can_revert: false, job: null }
const job = (o: Partial<NonNullable<DownloaderStatus['job']>> = {}) => ({ id: 1, state: 'running' as const, phase: 'checking' as const, outcome: '' as const, error: '', detail: '', from: '2026.12.12', to: '', applied: false, ...o })
const card = async () => { const w = mount(DownloaderCard); await flushPromises(); return w }
const note = (w: Awaited<ReturnType<typeof card>>) => w.find('[data-testid=dl-note]')

beforeEach(() => { Object.values(m).forEach((f) => f.mockReset()); setLocale('en'); vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers() })

describe('DownloaderCard', () => {
  it('shows the version and where it comes from', async () => {
    m.status.mockResolvedValue(base)
    const w = await card()
    expect(w.get('[data-testid=dl-version]').text()).toBe('2026.12.12'); expect(w.get('[data-testid=dl-source]').text()).toBe('built in')
    m.status.mockResolvedValue({ ...base, source: 'updated', installed: '2026.12.20', can_revert: true })
    const w2 = await card()
    expect(w2.get('[data-testid=dl-source]').text()).toBe('updated'); expect(w2.find('[data-testid=dl-revert]').exists()).toBe(true)
  })
  it('check shows installed versus latest and offers the update', async () => {
    m.status.mockResolvedValue(base)
    m.check.mockResolvedValue({ ...base, latest: '2026.12.20', update_available: true, checked_at: 1 })
    const w = await card()
    await w.get('[data-testid=dl-check]').trigger('click'); await flushPromises()
    expect(note(w).text()).toContain('2026.12.20'); expect(w.text()).toContain('Latest version: 2026.12.20')
    m.check.mockResolvedValue({ ...base, latest: '2026.12.12' })
    await w.get('[data-testid=dl-check]').trigger('click'); await flushPromises()
    expect(note(w).text()).toContain('up to date')
  })
  it('polls a running update to its result and says when it waits for running downloads', async () => {
    m.status.mockResolvedValueOnce(base)
    m.update.mockResolvedValue({ ...base, job: job() })
    m.status.mockResolvedValueOnce({ ...base, job: job({ phase: 'downloading' }) })
    m.status.mockResolvedValue({ ...base, job: job({ state: 'done', outcome: 'updated', to: '2026.12.20', applied: false }), pending: '2026.12.20' })
    const w = await card()
    await w.get('[data-testid=dl-update]').trigger('click'); await flushPromises()
    expect(note(w).text()).toContain('Looking for'); expect(w.get('[data-testid=dl-update]').attributes('disabled')).toBeDefined()
    await vi.advanceTimersByTimeAsync(1000); await flushPromises()
    expect(note(w).text()).toContain('Downloading')
    await vi.advanceTimersByTimeAsync(1000); await flushPromises()
    expect(note(w).text()).toContain('starts when the running downloads finish')
    expect(w.get('[data-testid=dl-update]').attributes('disabled')).toBeUndefined()
  })
  it.each([['ytd_offline', 'No internet'], ['ytd_hash_mismatch', 'checksum'], ['ytd_validation_failed', 'keeps working'], ['ytd_pypi_unreachable', 'PyPI']])(
    'a %s failure is a calm inline note, not a toast or raw English', async (code, word) => {
      m.status.mockResolvedValue({ ...base, job: job({ state: 'failed', error: code, detail: 'raw technical text' }) })
      const w = await card()
      expect(note(w).classes()).toContain('warn'); expect(note(w).text()).toContain(word)
      expect(w.find('details code').text()).toBe('raw technical text')
    })
  it('shows the same note in Persian', async () => {
    setLocale('fa')
    m.status.mockResolvedValue({ ...base, bad: { version: '2026.12.20', reason: 'ImportError' } })
    const w = await card()
    expect(note(w).text()).toContain('دانلودکنندهٔ همراه برنامه'); expect(w.get('[data-testid=dl-source]').text()).toBe('همراه برنامه')
  })
  it('ignores a late answer about an older job', async () => {
    m.status.mockResolvedValueOnce({ ...base, job: job({ id: 2, state: 'done', outcome: 'current' }) })
    const w = await card()
    m.update.mockResolvedValue({ ...base, job: job({ id: 1, state: 'failed', error: 'ytd_failed' }) })
    await w.get('[data-testid=dl-update]').trigger('click'); await flushPromises()
    expect(note(w).text()).toContain('newest version')
  })
  it('stops polling when it is removed', async () => {
    m.status.mockResolvedValue({ ...base, job: job() })
    const w = await card()
    const calls = m.status.mock.calls.length
    w.unmount(); await vi.advanceTimersByTimeAsync(5000)
    expect(m.status.mock.calls.length).toBe(calls)
  })
})
