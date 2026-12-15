import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { bindMediaSession } from '../lib/mediaSession'
import { sleepElapsed, sleepMinutesLeft, startSleep } from '../lib/sleep'
import VideoPlayer from './VideoPlayer.vue'

const tick = () => new Promise((r) => setTimeout(r, 40))

describe('sleep timer logic', () => {
  it('counts down from now and "end" never elapses by time', () => {
    const s = startSleep(15, 1000)
    expect(s.deadline).toBe(1000 + 15 * 60_000)
    expect([sleepElapsed(s, 1000), sleepElapsed(s, s.deadline!)]).toEqual([false, true])
    expect(sleepMinutesLeft(s, 1000 + 60_000)).toBe(14)
    const end = startSleep('end', 0)
    expect([end.deadline, sleepElapsed(end, 1e12), sleepMinutesLeft(end, 5)]).toEqual([null, false, null])
    expect(sleepElapsed(null, 5)).toBe(false)
  })
})

describe('media session', () => {
  it('sets metadata and handlers, hides missing prev/next, and cleans up', () => {
    const handlers: Record<string, unknown> = {}
    const ms = { metadata: null as unknown, playbackState: 'playing', setActionHandler: (a: string, h: unknown) => { handlers[a] = h } }
    class Meta { constructor(public init: unknown) {} }
    const h = { play: vi.fn(), pause: vi.fn(), seekTo: vi.fn(), seekBy: vi.fn(), next: vi.fn() }
    const off = bindMediaSession({ title: 'T', artwork: '/a.jpg' }, h, { mediaSession: ms }, Meta)
    expect((ms.metadata as Meta).init).toMatchObject({ title: 'T', artwork: [{ src: '/a.jpg' }] })
    ;(handlers.seekto as (d: { seekTime: number }) => void)({ seekTime: 42 }); expect(h.seekTo).toHaveBeenCalledWith(42)
    ;(handlers.seekbackward as (d: object) => void)({}); expect(h.seekBy).toHaveBeenCalledWith(-10)
    expect(handlers.nexttrack).toBe(h.next); expect(handlers.previoustrack).toBeNull()
    off()
    expect(handlers.play).toBeNull(); expect(ms.playbackState).toBe('none')
  })
  it('is a no-op without the API', () => expect(() => bindMediaSession({ title: 'x' }, { play() {}, pause() {}, seekTo() {}, seekBy() {} }, {})()).not.toThrow())
})

describe('VideoPlayer audio-only and sleep', () => {
  beforeEach(() => { localStorage.clear(); vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined) })
  const base = { src: '/x.mp4', startAt: 0, hasPrev: false, hasNext: false, autoplay: false, fa: [], en: [], title: 'My video' }
  it('hides the picture and remembers the choice', async () => {
    const w = mount(VideoPlayer, { props: base })
    expect(w.find('[data-testid=audio-cover]').exists()).toBe(false)
    await w.find('[data-testid=more-btn]').trigger('click')
    await w.find('[data-testid=audio-btn]').trigger('click')
    expect(w.find('.player').classes()).toContain('audio-only')
    expect(w.find('[data-testid=audio-cover]').text()).toBe('My video')
    expect(localStorage.getItem('pardeh.audioOnly')).toBe('1')
    w.unmount()
  })
  it('offers 15/30/60 min and end of video, and "end" swallows the ended event', async () => {
    const w = mount(VideoPlayer, { props: base })
    await w.find('[data-testid=more-btn]').trigger('click')
    await w.find('[data-testid=sleep-btn]').trigger('click')
    expect(w.findAll('[data-testid=sleep-menu] button').map((b) => b.text())).toEqual(['15m', '30m', '60m', expect.any(String)])
    await w.findAll('[data-testid=sleep-menu] button')[3].trigger('click')
    await w.find('video').trigger('ended')
    expect(w.emitted('ended')).toBeUndefined()
    await w.find('video').trigger('ended')
    expect(w.emitted('ended')).toHaveLength(1)
    w.unmount()
  })
})
