import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const m = { info: vi.fn(), reveal: vi.fn(), open: vi.fn(), pair: vi.fn(), token: vi.fn(), rotate: vi.fn() }
vi.mock('../api', () => ({ api: {
  extensionInfo: (...a: unknown[]) => m.info(...a), extensionReveal: (...a: unknown[]) => m.reveal(...a), extensionOpen: (...a: unknown[]) => m.open(...a),
  extensionPair: (...a: unknown[]) => m.pair(...a), pairingToken: (...a: unknown[]) => m.token(...a), rotateToken: (...a: unknown[]) => m.rotate(...a),
} }))
import BrowserExtensionCard from './BrowserExtensionCard.vue'

const link = { connected: false, paired_at: null, last_seen: null, last_cookies_at: null }
const edge = { id: 'edge', name: 'Edge', kind: 'chromium', extensions_page: 'edge://extensions', store: false }
const firefox = { id: 'firefox', name: 'Firefox', kind: 'firefox', extensions_page: 'about:debugging#/runtime/this-firefox', store: false }
const base = { path: 'C:\\Users\\me\\AppData\\Local\\Oly\\extension', found: true, desktop: true, xpi: false, link, browsers: [edge, firefox] }
const show = async (info: unknown) => { m.info.mockResolvedValue(info); const w = mount(BrowserExtensionCard); await flushPromises(); return w }

beforeEach(() => {
  Object.values(m).forEach((f) => f.mockReset())
  m.token.mockResolvedValue({ token: 'tok' }); m.reveal.mockResolvedValue(undefined); m.open.mockResolvedValue(undefined)
  m.pair.mockResolvedValue({ opened: true }); m.rotate.mockResolvedValue({ token: 'new' })
})

describe('BrowserExtensionCard', () => {
  it('shows the guided steps with the real folder path and the helper buttons', async () => {
    const w = await show(base)
    expect(w.get('[data-testid=ext-path]').text()).toBe(base.path)
    expect(w.find('[data-testid=ext-oneclick]').exists()).toBe(false)
    await w.get('[data-testid=ext-reveal]').trigger('click'); expect(m.reveal).toHaveBeenCalledTimes(1)
    await w.get('[data-testid=ext-launch]').trigger('click'); expect(m.open).toHaveBeenCalledWith('edge', 'extensions')
    expect(w.text()).not.toContain('project')
  })
  it('copies the extensions address of the chosen browser', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    const w = await show(base)
    await w.get('[data-testid=ext-copy]').trigger('click'); await flushPromises()
    expect(writeText).toHaveBeenCalledWith('edge://extensions')
    await w.get('[data-testid=ext-browser]').setValue('firefox')
    await w.get('[data-testid=ext-copy]').trigger('click'); await flushPromises()
    expect(writeText).toHaveBeenLastCalledWith(firefox.extensions_page)
  })
  it('is one click when the browser has a store page', async () => {
    const w = await show({ ...base, browsers: [{ ...edge, store: true }] })
    expect(w.find('[data-testid=ext-manual-steps]').exists()).toBe(false)
    await w.get('[data-testid=ext-oneclick] button').trigger('click'); expect(m.open).toHaveBeenCalledWith('edge', 'store')
  })
  it('opens the signed file in Firefox when it is shipped', async () => {
    const w = await show({ ...base, xpi: true, browsers: [firefox] })
    await w.get('[data-testid=ext-oneclick] button').trigger('click'); expect(m.open).toHaveBeenCalledWith('firefox', 'xpi')
  })
  it('falls back to the debugging steps for Firefox without a signed file', async () => {
    const w = await show({ ...base, browsers: [firefox] })
    expect(w.find('[data-testid=ext-oneclick]').exists()).toBe(false)
    expect(w.get('[data-testid=ext-manual-steps]').text()).toContain('manifest.json')
  })
  it('explains when no browser is found or the build has no extension', async () => {
    expect((await show({ ...base, browsers: [] })).find('[data-testid=ext-nobrowser]').exists()).toBe(true)
    expect((await show({ ...base, found: false })).find('[data-testid=ext-missing]').exists()).toBe(true)
  })
  it('offers nothing to run outside the desktop app', async () => {
    const w = await show({ ...base, desktop: false })
    expect(w.find('[data-testid=ext-web]').exists()).toBe(true)
    expect(w.find('[data-testid=ext-connect]').exists()).toBe(false)
  })
  it('shows the three connection states', async () => {
    expect((await show(base)).get('[data-testid=ext-status]').classes()).toContain('muted')
    const paired = await show({ ...base, link: { ...link, connected: true, paired_at: 1 } })
    expect(paired.get('[data-testid=ext-status]').classes()).toContain('ok')
    const sent = await show({ ...base, link: { connected: true, paired_at: 1, last_seen: 2, last_cookies_at: 1893456000 } })
    expect(sent.get('[data-testid=ext-status]').text()).toMatch(/20\d\d|۲۰|۱۴/)
  })
  it('connects automatically through the engine and keeps manual pairing as a fallback', async () => {
    const w = await show(base)
    await w.get('[data-testid=ext-connect]').trigger('click'); await flushPromises()
    expect(m.pair).toHaveBeenCalledWith('edge')
    expect(w.find('[data-testid=ext-note]').exists()).toBe(true)
    expect((w.get('details input').element as HTMLInputElement).value).toBe('tok')
    w.unmount()  // stops polling
  })
})
