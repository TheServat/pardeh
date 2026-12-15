import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const summary = vi.fn(); const requestSummary = vi.fn(); const settings = vi.fn(); const saveSettings = vi.fn()
vi.mock('../api', () => ({
  ApiError: class extends Error { constructor(public status: number, m: string) { super(m) } },
  api: {
    summary: (...a: unknown[]) => summary(...a), requestSummary: (...a: unknown[]) => requestSummary(...a),
    publicSettings: () => settings(), settings: () => settings(), saveSettings: (...a: unknown[]) => saveSettings(...a), cancelJob: vi.fn(),
  },
}))
import { ApiError } from '../api'
import SummaryPanel from './SummaryPanel.vue'

const S = (over = {}) => ({ video_id: 1, lang: 'fa', length: 'short', provider: 'gemini', model: 'm', markdown: '# T\n- point [01:05]\n<b>x</b>', created_at: '', transcript_hash: 'h', stale: false, ...over })
beforeEach(() => {
  for (const m of [summary, requestSummary, settings, saveSettings]) m.mockReset()
  settings.mockResolvedValue({ settings: { summary_provider: 'ollama', summary_lang: 'en', summary_length: 'detailed' } })
  saveSettings.mockResolvedValue({})
})

describe('SummaryPanel', () => {
  it('starts from the saved defaults, renders safely and makes timestamps seekable', async () => {
    summary.mockResolvedValue(S())
    const w = mount(SummaryPanel, { props: { videoId: 1 } })
    await flushPromises()
    expect(summary).toHaveBeenCalledWith(1, 'en', 'detailed', expect.anything())
    expect(w.find('a.ts').attributes('data-t')).toBe('65')
    expect(w.find('.md').html()).not.toContain('<b>')
    const v = document.createElement('video'); v.play = vi.fn(() => Promise.resolve()); document.body.appendChild(v)
    await w.find('a.ts').trigger('click')
    expect(v.currentTime).toBe(65)
    v.remove()
  })
  it('shows the empty state on 404 and the stale notice', async () => {
    summary.mockRejectedValueOnce(new ApiError(404, 'nf'))
    const w = mount(SummaryPanel, { props: { videoId: 1 } })
    await flushPromises()
    expect(w.text()).toContain('هنوز خلاصه')
    summary.mockResolvedValue(S({ stale: true }))
    await w.setProps({ videoId: 1 })
    expect(w.find('[data-testid=stale]').exists()).toBe(false)
  })
  it('requests a forced regeneration when a summary exists and persists the choice', async () => {
    summary.mockResolvedValue(S({ stale: true }))
    requestSummary.mockResolvedValue({ cached: false, job: { id: 5 } })
    const w = mount(SummaryPanel, { props: { videoId: 1 } })
    await flushPromises()
    expect(w.find('[data-testid=stale]').exists()).toBe(true)
    await w.find('.pb-main').trigger('click'); await flushPromises()
    expect(requestSummary).toHaveBeenCalledWith(1, { lang: 'en', length: 'detailed', provider: 'ollama', force: true })
    expect(saveSettings).toHaveBeenCalled()
  })
  it('ignores a late response for a superseded selection', async () => {
    let resolveFirst: (v: unknown) => void = () => undefined
    summary.mockImplementationOnce(() => new Promise((r) => { resolveFirst = r }))
    summary.mockResolvedValueOnce(S({ markdown: 'newer' }))
    const w = mount(SummaryPanel, { props: { videoId: 1 } })
    await flushPromises()
    await w.findAll('select')[2].setValue('short'); await flushPromises()
    resolveFirst(S({ markdown: 'older' })); await flushPromises()
    expect(w.find('.md').text()).toBe('newer')
  })
})
