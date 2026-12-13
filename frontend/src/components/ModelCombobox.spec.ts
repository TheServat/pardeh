import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { ModelList } from '../types'

const models = vi.fn()
vi.mock('../api', () => ({ ApiError: class extends Error {}, api: { models: (...a: unknown[]) => models(...a) } }))
import ModelCombobox from './ModelCombobox.vue'

const M = (id: string, over = {}) => ({ id, name: id.split('/')[1] ?? id, ctx: 200000, price_in: 0.1, price_out: 0.5, free: false, cost_30min: 0.0077, role: null, reason: '', ...over })
const L = (over: Partial<ModelList> = {}): ModelList => ({
  provider: 'openrouter', task: 'translate', source: 'live', recommendation: null,
  models: [M('anthropic/claude-haiku-5.5', { role: 'recommended', reason: 'دلیل' }), M('google/gemma-4-31b-it:free', { free: true, price_in: 0, price_out: 0, cost_30min: 0 }), M('deepseek/v4')], ...over,
})
beforeEach(() => { models.mockReset() })
const mountIt = (props = {}) => mount(ModelCombobox, { props: { provider: 'openrouter', task: 'translate', modelValue: '', ...props } })

describe('ModelCombobox', () => {
  it('shows price, context, cost, free and recommended badges with the reason', async () => {
    models.mockResolvedValue(L())
    const w = mountIt(); await flushPromises()
    const opts = w.findAll('[role=option]')
    expect(opts).toHaveLength(3)
    expect(opts[0].text()).toContain('$0.10 / $0.50'); expect(opts[0].text()).toContain('200k'); expect(opts[0].text()).toContain('≈ $0.0077')
    expect(opts[0].text()).toContain('دلیل'); expect(opts[0].find('.mc-badge.recommended').exists()).toBe(true)
    expect(w.text()).toContain('google/gemma-4-31b-it:free'); expect(w.findAll('.mc-badge.free')).toHaveLength(1)
  })
  it('filters by typed text and selects with the keyboard', async () => {
    models.mockResolvedValue(L())
    const w = mountIt(); await flushPromises()
    const input = w.find('input'); await input.setValue('gemma')
    expect(w.findAll('[role=option]')).toHaveLength(1)
    await input.trigger('keydown', { key: 'Enter' })
    expect(w.emitted('update:modelValue')![0]).toEqual(['google/gemma-4-31b-it:free'])
  })
  it('accepts a manual id that is not in the list on Enter and on blur', async () => {
    models.mockResolvedValue(L())
    const w = mountIt(); await flushPromises()
    const input = w.find('input'); await input.setValue('my/custom-model')
    await input.trigger('keydown', { key: 'Enter' })
    expect(w.emitted('update:modelValue')![0]).toEqual(['my/custom-model'])
    await input.setValue('other/one'); await input.trigger('blur')
    expect(w.emitted('update:modelValue')![1]).toEqual(['other/one'])
  })
  it('ignores a stale response and aborts the request when the provider changes', async () => {
    const pending: Array<{ res: (l: ModelList) => void; signal: AbortSignal }> = []
    models.mockImplementation((_p, _t, signal) => new Promise((res) => pending.push({ res, signal })))
    const w = mountIt(); await flushPromises()
    await w.setProps({ provider: 'gemini' }); await flushPromises()
    expect(pending[0].signal.aborted).toBe(true)
    pending[1].res(L({ provider: 'gemini', models: [M('gemini-2.5-flash')] }))
    pending[0].res(L({ models: [M('old/stale-model')] }))
    await flushPromises()
    expect(w.text()).toContain('gemini-2.5-flash'); expect(w.text()).not.toContain('stale-model')
  })
  it('aborts on unmount and warns on stale lists and a missing top recommendation', async () => {
    let sig!: AbortSignal
    models.mockImplementation((_p, _t, s) => { sig = s; return new Promise(() => undefined) })
    mountIt().unmount(); expect(sig.aborted).toBe(true)
    models.mockReset()
    models.mockResolvedValue(L({ source: 'stale', recommendation: { id: 'google/gemma-4-31b-it:free', reason: '', unavailable: ['anthropic/claude-haiku-5.5'], top_available: false } }))
    const w = mountIt(); await flushPromises()
    expect(w.find('.error').exists()).toBe(true); expect(w.find('.mc-note code').text()).toBe('google/gemma-4-31b-it:free')
    await w.find('.mc-note button').trigger('click')
    expect(w.emitted('update:modelValue')![0]).toEqual(['google/gemma-4-31b-it:free'])
  })
})
