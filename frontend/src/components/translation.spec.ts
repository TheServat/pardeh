import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'

const glossary = vi.fn(); const saveGlossary = vi.fn(); const resetGlossary = vi.fn(); const translationInfo = vi.fn()
vi.mock('../api', () => ({ ApiError: class extends Error {}, api: {
  glossary: (...a: unknown[]) => glossary(...a), saveGlossary: (...a: unknown[]) => saveGlossary(...a),
  resetGlossary: (...a: unknown[]) => resetGlossary(...a), translationInfo: (...a: unknown[]) => translationInfo(...a) } }))
import TranslationPanel from './TranslationPanel.vue'
import TranslationSettings from './TranslationSettings.vue'
import type { Settings } from '../types'

beforeEach(() => {
  for (const m of [glossary, saveGlossary, resetGlossary, translationInfo]) m.mockReset()
  glossary.mockResolvedValue({ transcript_hash: 'h', edited: false, terms: [{ en: 'GPU', fa: '', keep: true }, { en: 'loss', fa: 'زیان', keep: false }] })
  translationInfo.mockResolvedValue({ info: { mode: 'llm', model: 'anthropic/claude-haiku-5.5', input_tokens: 900, output_tokens: 300, cost_usd: 0.0081, fallback_sentences: [3], shortened_cues: 2 } })
})

describe('TranslationPanel', () => {
  it('shows the cost, tokens and fallbacks of the track', async () => {
    const w = mount(TranslationPanel, { props: { videoId: 1, hasFa: true } }); await flushPromises()
    const text = w.find('[data-testid=translation-info]').text()
    expect(text).toContain('llm'); expect(text).toContain('$0.0081'); expect(text).toContain('1200'); expect(text).toContain('anthropic/claude-haiku-5.5')
  })
  it('lists terms, saves edits trimmed and drops empty rows', async () => {
    saveGlossary.mockResolvedValue({ transcript_hash: '', edited: true, terms: [{ en: 'loss', fa: 'زیان', keep: false }] })
    const w = mount(TranslationPanel, { props: { videoId: 1, hasFa: false } }); await flushPromises()
    await w.find('.tr-toggle').trigger('click')
    expect(w.findAll('[data-testid=term]')).toHaveLength(2)
    await w.findAll('[data-testid=term] button')[0].trigger('click')  // remove GPU
    await w.find('[data-testid=glossary-add]').trigger('click')  // a blank row that must not be saved
    await w.find('[data-testid=glossary-save]').trigger('click'); await flushPromises()
    expect(saveGlossary).toHaveBeenCalledWith(1, [{ en: 'loss', fa: 'زیان', keep: false }])
    expect(w.text()).toContain('ویرایش‌شده')
  })
  it('ignores a stale response after the video changed', async () => {
    let late: (v: unknown) => void = () => undefined
    glossary.mockReturnValueOnce(new Promise(r => { late = r }))
    const w = mount(TranslationPanel, { props: { videoId: 1, hasFa: false } })
    glossary.mockResolvedValueOnce({ transcript_hash: '', edited: false, terms: [{ en: 'new', fa: 'نو', keep: false }] })
    await w.setProps({ videoId: 2 }); await flushPromises()
    late({ transcript_hash: '', edited: false, terms: [{ en: 'old', fa: 'کهنه', keep: false }] }); await flushPromises()
    await w.find('.tr-toggle').trigger('click')
    expect(w.find('[data-testid=term] input').element).toHaveProperty('value', 'new')
  })
})

describe('TranslationSettings', () => {
  const base = { translation_mode: 'auto', translate_sentence_batch: 40, translate_glossary: true, shorten_long_cues: true, max_cps: 17, persian_digits: 'keep' } as unknown as Settings
  it('explains the chosen mode and shows LLM options only when relevant', async () => {
    const s = reactive({ ...base })
    const w = mount(TranslationSettings, { props: { s } })
    expect(w.find('#tr-batch').exists()).toBe(false)
    await w.find('[data-testid=tr-mode]').setValue('llm')
    expect(s.translation_mode).toBe('llm')
    expect(w.find('#tr-batch').exists()).toBe(true); expect(w.find('#tr-shorten').exists()).toBe(true)
    expect(w.find('[data-testid=tr-hint]').text()).toContain('Haiku')
    await w.find('[data-testid=tr-mode]').setValue('google')
    expect(w.find('#tr-batch').exists()).toBe(false); expect(w.find('#tr-shorten').exists()).toBe(false)
  })
})
