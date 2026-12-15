import { RouterLinkStub, config, flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { learningApi } from '../learningApi'
import { closeMini, mini, openMini, shouldMini } from '../miniplayer'
import Flashcards from './Flashcards.vue'
import TranscriptPanel from './TranscriptPanel.vue'
import VideoPlayer from './VideoPlayer.vue'
import WordPopover from './WordPopover.vue'

config.global.stubs = { ...config.global.stubs, RouterLink: RouterLinkStub }  // components render links without a router
const tick = () => new Promise((r) => setTimeout(r, 40))
const rows = [
  { key: 0, start: 0, end: 2, en: 'Hello there', fa: 'سلام', enIndex: 0, faIndexes: [0] },
  { key: 1, start: 2, end: 4, en: 'How are you', fa: 'حال شما', enIndex: 1, faIndexes: [1] },
]
const panel = (extra: Record<string, unknown> = {}) => mount(TranscriptPanel, {
  props: { rows, time: 0, bookmarks: [], collapsed: false, canEditFa: true, ...extra }, global: { stubs: { teleport: true } },
})

describe('TranscriptPanel', () => {
  beforeEach(() => { Element.prototype.scrollTo = vi.fn() as never })
  it('renders bilingual rows and seeks on a time click', async () => {
    const w = panel()
    expect(w.findAll('.tr-row')).toHaveLength(2)
    expect(w.find('.tr-fa').attributes('dir')).toBe('rtl')
    expect(w.find('.tr-en').attributes('dir')).toBe('ltr')
    await w.findAll('.tr-time')[1].trigger('click')
    expect(w.emitted('seek')![0]).toEqual([2])
  })
  it('marks the current row and follows it', async () => {
    const w = panel({ time: 2.5 })
    expect(w.findAll('.tr-row')[1].classes()).toContain('now')
    await w.setProps({ time: 0.5 })
    await tick()
    expect(w.findAll('.tr-row')[0].classes()).toContain('now')
    expect(Element.prototype.scrollTo).toHaveBeenCalled()
  })
  it('does not follow while the user scrolls', async () => {
    const w = panel({ time: 0.5 })
    await w.find('.tr-list').trigger('wheel')
    ;(Element.prototype.scrollTo as ReturnType<typeof vi.fn>).mockClear()
    await w.setProps({ time: 2.5 })
    await tick()
    expect(Element.prototype.scrollTo).not.toHaveBeenCalled()
    expect(w.find('.follow-btn').exists()).toBe(true)
  })
  it('filters by search text in either language', async () => {
    const w = panel()
    await w.find('input[type=search]').setValue('حال')
    expect(w.findAll('.tr-row')).toHaveLength(1)
    await w.find('input[type=search]').setValue('zzz')
    expect(w.findAll('.tr-row')).toHaveLength(0)
  })
  it('emits the clicked word with its sentence and the row time', async () => {
    const w = panel()
    await w.findAll('.w')[1].trigger('click', { clientX: 10, clientY: 20 })
    expect(w.emitted('word')![0][0]).toMatchObject({ word: 'there', sentence: 'Hello there', sentenceFa: 'سلام', time: 0, x: 10, y: 20 })
  })
  it('collapses, edits a cue and manages bookmarks', async () => {
    const w = panel({ bookmarks: [{ id: 7, video_id: 1, at_ms: 5000, note: 'idea' }] })
    await w.find('.tr-head button').trigger('click')
    expect(w.emitted('toggle')).toHaveLength(1)
    await w.find('.tr-en .edit').trigger('click')
    await w.find('textarea').setValue('Hi there')
    await w.find('.tr-en .btn-primary').trigger('click')
    expect(w.emitted('edit')![0]).toEqual([{ track: 'en', index: 0, text: 'Hi there' }])
    await w.find('[data-testid=marks-tab]').trigger('click')
    expect(w.find('[data-testid=marks] input').element).toHaveProperty('value', 'idea')
    await w.find('.mark-row .mark-del').trigger('click')
    expect(w.emitted('bookmarkDelete')![0]).toEqual([7])
    await w.find('.add-mark').trigger('click')
    expect(w.emitted('bookmarkAdd')).toHaveLength(1)
  })
  it('hides the body when collapsed', () => {
    const w = panel({ collapsed: true })
    expect(w.find('.tr-list').exists()).toBe(false)
  })
})

describe('WordPopover', () => {
  const pick = { word: 'hello', sentence: 'Hello there', sentenceFa: 'سلام', time: 1, x: 100, y: 100 }
  it('shows loading, meaning and error states and disables save until ready', async () => {
    const w = mount(WordPopover, { props: { pick, state: 'loading', meaning: '', saved: false, saving: false }, global: { stubs: { teleport: true } } })
    expect(w.find('[data-testid=save-word]').attributes('disabled')).toBeDefined()
    await w.setProps({ state: 'ready', meaning: 'سلام' })
    expect(w.find('[data-testid=meaning]').text()).toBe('سلام')
    await w.find('[data-testid=save-word]').trigger('click')
    expect(w.emitted('save')).toHaveLength(1)
    await w.setProps({ saved: true })
    expect(w.find('[data-testid=save-word]').attributes('disabled')).toBeDefined()
    await w.setProps({ state: 'error', saved: false })
    await w.find('p.error .btn').trigger('click')
    expect(w.emitted('retry')).toHaveLength(1)
    w.unmount()
  })
  it('closes on Escape', async () => {
    const w = mount(WordPopover, { props: { pick, state: 'ready', meaning: 'x', saved: false, saving: false }, attachTo: document.body })
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })
})

describe('Flashcards', () => {
  const card = (id: number, reps = 0) => ({ id, word: 'w' + id, meaning: 'm' + id, sentence: 's', sentence_fa: '', video_id: null, video_title: null, at: 0, ease: 2.5, interval_days: 0, reps, due_at: 0, created_at: '' })
  it('reveals, answers once even when clicked twice, and finishes', async () => {
    let release: (v: unknown) => void = () => undefined
    const spy = vi.spyOn(learningApi, 'review').mockImplementation(() => new Promise((r) => { release = r as never }))
    const w = mount(Flashcards, { props: { cards: [card(1)] } })
    expect(w.find('[data-testid=flash-meaning]').exists()).toBe(false)
    await w.find('button.btn-primary').trigger('click')
    expect(w.find('[data-testid=flash-meaning]').text()).toBe('m1')
    await w.find('[data-testid=answer-2]').trigger('click')
    await w.find('[data-testid=answer-2]').trigger('click')  // double submit
    expect(spy).toHaveBeenCalledTimes(1)
    expect(spy).toHaveBeenCalledWith(1, 2, 0)
    release({ applied: true, card: card(1, 1) })
    await flushPromises()
    expect(w.emitted('done')![0]).toEqual([1])
    spy.mockRestore()
  })
  it('requeues a lapsed card at the end of the session', async () => {
    const spy = vi.spyOn(learningApi, 'review').mockResolvedValue({ applied: true, card: card(1, 0) })
    const w = mount(Flashcards, { props: { cards: [card(1)] } })
    await w.find('button.btn-primary').trigger('click')
    await w.find('[data-testid=answer-0]').trigger('click')
    await flushPromises()
    expect(w.emitted('done')).toBeUndefined()
    expect(w.find('.flash-word').text()).toBe('w1')
    spy.mockRestore()
  })
})

describe('VideoPlayer learning features', () => {
  const base = {
    src: '/x.mp4', startAt: 0, hasPrev: false, hasNext: false, autoplay: false,
    fa: [{ start: 0, end: 5, text: 'سلام دنیا' }], en: [{ start: 0, end: 5, text: 'Hello world' }],
  }
  beforeEach(() => {
    localStorage.clear()
    vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined)
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(() => Promise.resolve())
  })
  it('pauses and emits the word with both sentences when an English word is clicked', async () => {
    const w = mount(VideoPlayer, { props: base })
    await tick()
    await w.findAll('.subs .line.en .w')[1].trigger('click', { clientX: 5, clientY: 6 })
    expect(HTMLMediaElement.prototype.pause).toHaveBeenCalled()
    expect(w.emitted('word')![0][0]).toMatchObject({ word: 'world', sentence: 'Hello world', sentenceFa: 'سلام دنیا' })
    expect(w.findAll('.subs .line.fa .w')).toHaveLength(0)
    w.unmount()
  })
  it('emits bookmark and offset steps from the keyboard', async () => {
    const w = mount(VideoPlayer, { props: { ...base, offsets: { en: 0.2 } }, attachTo: document.body })
    await tick()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'b' }))
    window.dispatchEvent(new KeyboardEvent('keydown', { key: ']' }))
    window.dispatchEvent(new KeyboardEvent('keydown', { key: '[' }))
    expect(w.emitted('bookmark')).toHaveLength(1)
    expect(w.emitted('offset')).toEqual([['en', 0.3], ['en', 0.1]])
    w.unmount()
  })
  it('toggles sentence repeat and auto-pause with keys', async () => {
    const w = mount(VideoPlayer, { props: base, attachTo: document.body })
    await tick()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'r' }))
    await tick()
    expect(w.find('[data-testid=loop-btn]').classes()).toContain('on')
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'r' }))
    await tick()
    expect(w.find('[data-testid=loop-btn]').classes()).not.toContain('on')
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'a' }))
    await tick()
    expect(localStorage.getItem('pardeh.autopause')).toBe('1')
    w.unmount()
  })
  it('draws bookmark markers on the seek bar and the settings offsets', async () => {
    const w = mount(VideoPlayer, { props: { ...base, bookmarks: [{ id: 1, video_id: 1, at_ms: 1000, note: 'n' }], offsets: { en: -0.5 } } })
    expect(w.findAll('[data-testid=mark]')).toHaveLength(1)
    await w.find('button[aria-expanded]').trigger('click')
    expect(w.find('[data-testid=offsets]').exists()).toBe(true)
    expect(w.text()).toContain('-0.5s')
    await w.find('button[aria-label="en +0.1"]').trigger('click')
    expect(w.emitted('offset')![0]).toEqual(['en', -0.4])
    w.unmount()
  })
})

describe('mini player state', () => {
  it('only a playing video moves to the corner, and not onto another watch page', () => {
    expect(shouldMini({ playing: true, time: 3 }, '/')).toBe(true)
    expect(shouldMini({ playing: false, time: 3 }, '/')).toBe(false)
    expect(shouldMini({ playing: true, time: 3 }, '/watch/9')).toBe(false)
    expect(shouldMini(undefined, '/')).toBe(false)
    openMini({ id: 1, title: 't', src: '/s', position: 3 })
    expect(mini.value?.id).toBe(1)
    closeMini()
    expect(mini.value).toBeNull()
  })
})
