import { RouterLinkStub, config, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { comprehension } from '../learningStore'
import { sortByComprehension, statusKey, statusOf } from '../lib/wordStatus'
import TranscriptPanel from './TranscriptPanel.vue'
import VideoCard from './VideoCard.vue'
import VideoPlayer from './VideoPlayer.vue'
import WordPopover from './WordPopover.vue'

config.global.stubs = { ...config.global.stubs, RouterLink: RouterLinkStub, VideoMenu: true }
const tick = () => new Promise((r) => setTimeout(r, 40))

describe('word status helpers', () => {
  it('maps tokens to a state with the server key normalisation', () => {
    const st = { dogs: 'known', "don't": 'learning' } as Record<string, string>
    expect(statusKey('Don’t')).toBe("don't")
    expect([statusOf(st, 'Dogs'), statusOf(st, 'Don’t'), statusOf(st, 'cat'), statusOf(undefined, 'x')]).toEqual(['known', 'learning', 'new', 'new'])
  })
  it('sorts by comprehension with unscored videos last and keeps server order for newest', () => {
    const vs = [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }]
    const sc = { 1: 20, 2: null, 3: 90 } as Record<number, number | null>
    expect(sortByComprehension(vs, 'newest', sc)).toBe(vs)
    expect(sortByComprehension(vs, 'comprehension-high', sc).map((v) => v.id)).toEqual([3, 1, 2, 4])
    expect(sortByComprehension(vs, 'comprehension-low', sc).map((v) => v.id)).toEqual([1, 3, 2, 4])
  })
})

describe('status colouring', () => {
  beforeEach(() => { localStorage.clear(); vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined) })
  const statuses = { hello: 'known', world: 'learning' }
  it('colours English words in the overlay by status', async () => {
    const w = mount(VideoPlayer, { props: { src: '/x.mp4', startAt: 0, hasPrev: false, hasNext: false, autoplay: false, fa: [], en: [{ start: 0, end: 5, text: 'Hello brave world' }], statuses } })
    await tick()
    expect(w.findAll('.subs .w').map((x) => x.classes().find((c) => c.startsWith('st-')))).toEqual(['st-known', 'st-new', 'st-learning'])
    w.unmount()
  })
  it('colours the transcript the same way', () => {
    const rows = [{ key: 0, start: 0, end: 2, en: 'Hello brave world', faIndexes: [] }]
    const w = mount(TranscriptPanel, { props: { rows, time: 0, bookmarks: [], collapsed: false, canEditFa: false, statuses } })
    expect(w.findAll('.w').map((x) => x.classes().find((c) => c.startsWith('st-')))).toEqual(['st-known', 'st-new', 'st-learning'])
  })
})

describe('known word button and comprehension badge', () => {
  it('the popover emits known once the meaning is ready', async () => {
    const pick = { word: 'hello', sentence: '', sentenceFa: '', time: 0, x: 1, y: 1 }
    const w = mount(WordPopover, { props: { pick, state: 'loading', meaning: '', saved: false, saving: false }, global: { stubs: { teleport: true } } })
    expect(w.find('[data-testid=known-word]').attributes('disabled')).toBeDefined()
    await w.setProps({ state: 'ready', meaning: 'سلام' })
    await w.find('[data-testid=known-word]').trigger('click')
    expect(w.emitted('known')).toHaveLength(1)
    w.unmount()
  })
  it('video cards show the comprehension percentage when known', async () => {
    const video = { id: 7, title: 'T', duration: 100, position: 0, subtitles: [], categories: [], tags: [], has_thumb: false, playable: true, status: 'ready' } as never
    const w = mount(VideoCard, { props: { video } })
    expect(w.find('[data-testid=comp-badge]').exists()).toBe(false)
    comprehension[7] = 64
    await tick()
    expect(w.find('[data-testid=comp-badge]').text()).toBe('64%')
    delete comprehension[7]
  })
})
