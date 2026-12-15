import { flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { setLocale } from '../i18n'

const state = { ready: ref(true), available: ref(true), speakingKey: ref<string | null>(null) }
const speak = vi.fn(), load = vi.fn(async () => undefined)
vi.mock('../lib/speech', () => ({ speech: { get ready() { return state.ready }, get available() { return state.available }, get speakingKey() { return state.speakingKey }, speak: (...a: unknown[]) => speak(...a), load: () => load() } }))
import SpeakButton from './SpeakButton.vue'

beforeEach(() => { speak.mockReset(); load.mockClear(); state.ready.value = true; state.available.value = true; state.speakingKey.value = null; setLocale('en') })

describe('SpeakButton', () => {
  it('speaks the word when clicked and names it for screen readers', async () => {
    const w = mount(SpeakButton, { props: { text: 'serendipity' } }); await flushPromises()
    const b = w.get('[data-testid=speak]')
    expect(b.attributes('aria-label')).toContain('serendipity')
    await b.trigger('click')
    expect(speak).toHaveBeenCalledWith('serendipity', expect.any(String))
  })

  it('is keyboard operable (a real button) and reflects the speaking state', async () => {
    const w = mount(SpeakButton, { props: { text: 'hello' } }); await flushPromises()
    expect(w.get('[data-testid=speak]').element.tagName).toBe('BUTTON')
    await w.get('[data-testid=speak]').trigger('click')
    state.speakingKey.value = speak.mock.calls[0][1] as string; await flushPromises()
    expect(w.get('[data-testid=speak]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid=speak]').attributes('aria-label')).toBe('Stop speaking')
  })

  it('without a voice it is disabled and explains why', async () => {
    state.available.value = false
    const w = mount(SpeakButton, { props: { text: 'hello' } }); await flushPromises()
    expect(w.get('[data-testid=speak]').attributes('disabled')).toBeDefined()
    expect(w.get('.speak').attributes('title')).toMatch(/No English voice/)
    await w.get('[data-testid=speak]').trigger('click'); expect(speak).not.toHaveBeenCalled()
  })

  it('has Persian strings for the same keys', async () => {
    setLocale('fa')
    const w = mount(SpeakButton, { props: { text: 'hello' } }); await flushPromises()
    expect(w.get('[data-testid=speak]').attributes('aria-label')).toContain('تلفظ')
    setLocale('en')
  })
})
