import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { LocalModel, LocalModels } from '../types'

const localModels = vi.fn(), installModel = vi.fn(), cancelModel = vi.fn(), deleteModel = vi.fn()
vi.mock('../api', () => ({
  ApiError: class extends Error { constructor(public status: number, m = '') { super(m) } },
  api: { localModels: (...a: unknown[]) => localModels(...a), installModel: (...a: unknown[]) => installModel(...a), cancelModel: (...a: unknown[]) => cancelModel(...a), deleteModel: (...a: unknown[]) => deleteModel(...a) },
}))
import ModelsCard from './ModelsCard.vue'
import { ApiError } from '../api'
import { toasts } from '../toasts'

const M = (over: Partial<LocalModel> = {}): LocalModel => ({
  id: 'nava-fa', role: 'stt', name: 'Nava (Persian)', languages: ['fa'], size: 1_620_000_000, ram_mb: 2600, licence: 'MIT', licence_url: 'https://l', source_url: 'https://s',
  notice: '', attribution: '', optional: false, fits: true, recommended: false, state: 'not_installed', bytes_done: 0, bytes_total: 1_620_000_000, speed_bps: 0, eta_s: null, error: null, ...over,
})
const L = (models: LocalModel[]): LocalModels => ({ models, hardware: { ram_mb: 8192, gpu_name: '', vram_mb: 0 }, disk_free: 20e9 })

beforeEach(() => { vi.useFakeTimers(); [localModels, installModel, cancelModel, deleteModel].forEach((f) => f.mockReset()) })
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

describe('ModelsCard', () => {
  it('lists models with size, RAM, licence and the recommended badge', async () => {
    localModels.mockResolvedValue(L([M({ recommended: true }), M({ id: 'translategemma-4b', role: 'translate', name: 'TranslateGemma', notice: 'gemma', licence: 'Gemma Terms of Use', fits: false })]))
    const w = mount(ModelsCard); await flushPromises()
    const nava = w.get('[data-testid=model-nava-fa]')
    expect(nava.text()).toContain('Nava (Persian)'); expect(nava.text()).toContain('1.5 GB'); expect(nava.text()).toContain('2.5 GB'); expect(nava.text()).toContain('MIT')
    expect(nava.find('[data-testid=badge-recommended]').exists()).toBe(true)
    const tg = w.get('[data-testid=model-translategemma-4b]')
    expect(tg.find('[data-testid=badge-heavy]').exists()).toBe(true)
    expect(tg.find('[data-testid=gemma-notice]').text()).toContain('Gemma Terms of Use')
    expect(w.get('[data-testid=hardware]').text()).toContain('8.0 GB')
    w.unmount()
  })

  it('shows the licence, the data attribution and the real source host before the download (tinyasr)', async () => {
    localModels.mockResolvedValue(L([M({ id: 'tinyasr-en-fa', name: 'tinyasr en-fa', languages: ['fa', 'en'], size: 32e6, ram_mb: 300, licence: 'GPL-3.0-or-later', source_url: 'https://github.com/dkaraush/tinyasr',
      attribution: 'Trained mainly on YODAS v3 (ESPnet, CC BY 3.0).', recommended: true })]))
    const w = mount(ModelsCard); await flushPromises()
    const card = w.get('[data-testid=model-tinyasr-en-fa]')
    expect(card.get('[data-testid=attribution]').text()).toContain('CC BY 3.0')
    expect(card.text()).toContain('GPL-3.0-or-later'); expect(card.text()).toContain('github.com'); expect(card.text()).not.toContain('huggingface.co')
    expect(card.find('[data-testid=badge-recommended]').exists()).toBe(true)
    w.unmount()
  })

  it('installs on click, ignores a double click, and refreshes', async () => {
    localModels.mockResolvedValue(L([M()]))
    let release!: () => void
    installModel.mockReturnValue(new Promise<void>((r) => { release = r }))
    const w = mount(ModelsCard); await flushPromises()
    const btn = w.get('[data-testid=model-nava-fa] button')
    await btn.trigger('click'); await btn.trigger('click')
    expect(installModel).toHaveBeenCalledTimes(1); expect(installModel).toHaveBeenCalledWith('nava-fa')
    release(); await flushPromises()
    expect(localModels.mock.calls.length).toBeGreaterThanOrEqual(2)
    w.unmount()
  })

  it('shows progress, speed and polls only while downloading', async () => {
    const down = M({ state: 'downloading', bytes_done: 810_000_000, speed_bps: 5 * 1024 * 1024, eta_s: 65 })
    localModels.mockResolvedValueOnce(L([down])).mockResolvedValue(L([M({ state: 'installed', bytes_done: down.bytes_total })]))
    const w = mount(ModelsCard); await flushPromises()
    expect(w.get('[data-testid=progress]').text()).toContain('50%'); expect(w.get('[data-testid=progress]').text()).toContain('5.0 MB/s'); expect(w.get('[data-testid=progress]').text()).toContain('1:05')
    expect(w.get('[role=progressbar]').attributes('aria-valuenow')).toBe('50')
    const before = localModels.mock.calls.length
    await vi.advanceTimersByTimeAsync(1100); await flushPromises()
    expect(localModels.mock.calls.length).toBe(before + 1)
    expect(w.find('[data-testid=progress]').exists()).toBe(false)  // installed now
    await vi.advanceTimersByTimeAsync(5000)
    expect(localModels.mock.calls.length).toBe(before + 1)          // polling stopped
    w.unmount()
  })

  it('cancels a running download and asks before deleting', async () => {
    localModels.mockResolvedValue(L([M({ state: 'downloading', bytes_done: 10 })]))
    cancelModel.mockResolvedValue({})
    const w = mount(ModelsCard); await flushPromises()
    await w.get('[data-testid=model-nava-fa] button').trigger('click'); await flushPromises()
    expect(cancelModel).toHaveBeenCalledWith('nava-fa')
    w.unmount()

    localModels.mockResolvedValue(L([M({ state: 'installed' })]))
    const confirmSpy = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true)
    vi.stubGlobal('confirm', confirmSpy)
    deleteModel.mockResolvedValue(undefined)
    const w2 = mount(ModelsCard); await flushPromises()
    await w2.get('[data-testid=model-nava-fa] button').trigger('click'); await flushPromises()
    expect(deleteModel).not.toHaveBeenCalled()
    await w2.get('[data-testid=model-nava-fa] button').trigger('click'); await flushPromises()
    expect(deleteModel).toHaveBeenCalledWith('nava-fa')
    w2.unmount()
  })

  it('explains a failed install and offers a retry', async () => {
    localModels.mockResolvedValue(L([M({ state: 'failed', error: 'model_checksum' })]))
    const w = mount(ModelsCard); await flushPromises()
    expect(w.get('[data-testid=model-error]').text().length).toBeGreaterThan(5)
    expect(w.get('[data-testid=model-nava-fa] button').text()).toMatch(/Try again|تلاش دوباره/)
    w.unmount()
  })

  it('does not let an older response overwrite a newer one', async () => {
    let first!: (v: LocalModels) => void
    localModels.mockReturnValueOnce(new Promise<LocalModels>((r) => { first = r })).mockResolvedValue(L([M({ state: 'installed' })]))
    const w = mount(ModelsCard)               // request 1 hangs
    installModel.mockResolvedValue({})
    await flushPromises()
    ;(w.vm as unknown as { $: { setupState: { load: () => Promise<void> } } }).$.setupState.load()  // request 2 wins
    await flushPromises()
    first(L([M({ state: 'not_installed' })])); await flushPromises()
    expect(w.get('[data-testid=model-nava-fa]').classes()).toContain('installed')
    w.unmount()
  })

  it('an older backend (404) hides the section quietly and a failed load shows inline, never a toast', async () => {
    toasts.splice(0)
    localModels.mockRejectedValue(new ApiError(404, 'Not Found'))
    const w = mount(ModelsCard); await flushPromises()
    expect(w.emitted('unavailable')).toHaveLength(1); expect(toasts).toHaveLength(0)
    w.unmount()
    localModels.mockRejectedValue(new ApiError(500, 'boom'))
    const w2 = mount(ModelsCard); await flushPromises()
    expect(w2.find('[data-testid=load-failed]').exists()).toBe(true); expect(toasts).toHaveLength(0)
    w2.unmount()
  })
})
