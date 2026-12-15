import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import VideoPlayer from './VideoPlayer.vue'

const base = {
  src: '/x.mp4', startAt: 0, hasPrev: false, hasNext: false, autoplay: false,
  fa: [{ start: 0, end: 5, text: 'سلام دنیا' }], en: [{ start: 0, end: 5, text: 'Hello world' }],
}
const tick = () => new Promise((r) => setTimeout(r, 40))

describe('VideoPlayer dual subtitles', () => {
  it('renders Persian (RTL) and English together and toggles them', async () => {
    localStorage.clear()
    const w = mount(VideoPlayer, { props: base })
    await tick()
    const lines = w.findAll('.subs .line')
    expect(lines.map((l) => [l.text(), l.attributes('dir')])).toEqual([['سلام دنیا', 'rtl'], ['Hello world', 'ltr']])
    await w.find('button[aria-expanded]').trigger('click')            // open the CC menu
    await w.find('[data-testid=mode-en]').trigger('click')
    expect(w.findAll('.subs .line').map((l) => l.text())).toEqual(['Hello world'])
    await w.find('[data-testid=mode-fa]').trigger('click')
    expect(w.findAll('.subs .line').map((l) => l.text())).toEqual(['سلام دنیا'])
    await w.find('[data-testid=mode-off]').trigger('click')
    expect(w.findAll('.subs .line')).toHaveLength(0)
    await w.find('[data-testid=look-shadow]').trigger('click')
    expect(w.find('.player').classes()).toContain('look-shadow')
    w.unmount()
  })

  it('handles keyboard shortcuts for subtitle toggles', async () => {
    localStorage.clear()
    const w = mount(VideoPlayer, { props: base, attachTo: document.body })
    await tick()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'e' }))
    await tick()
    expect(w.findAll('.subs .line').map((l) => l.text())).toEqual(['سلام دنیا'])
    w.unmount()
  })
})

describe('VideoPlayer extras', () => {
  it('offers a Persian track choice only when two Persian tracks exist', async () => {
    localStorage.clear()
    const one = mount(VideoPlayer, { props: { ...base, faTracks: ['fa'], faTrack: 'fa' } })
    await one.find('button[aria-expanded]').trigger('click')
    expect(one.find('[data-testid="fa-tracks"]').exists()).toBe(false)
    const two = mount(VideoPlayer, { props: { ...base, faTracks: ['fa', 'fa-yt'], faTrack: 'fa' } })
    await two.find('button[aria-expanded]').trigger('click')
    await two.find('[data-testid="fa-tracks"] select').setValue('fa-yt')
    expect(two.emitted('faTrack')![0]).toEqual(['fa-yt'])
  })
  it('opens the shortcut overlay with ?', async () => {
    localStorage.clear()
    const w = mount(VideoPlayer, { props: base, attachTo: document.body })
    window.dispatchEvent(new KeyboardEvent('keydown', { key: '?' }))
    await tick()
    expect(w.find('[data-testid="help"]').exists()).toBe(true)
    w.unmount()
  })
})

describe('VideoPlayer practice tools', () => {
  it('marks chapters on the seek bar and sets an A-B section with V', async () => {
    localStorage.clear()
    const w = mount(VideoPlayer, { props: { ...base, chapters: [{ start: 0, title: 'Intro' }, { start: 20, title: 'Main' }] }, attachTo: document.body })
    await tick()
    Object.defineProperty(w.find('video').element, 'duration', { value: 60, configurable: true })
    await w.find('video').trigger('loadedmetadata')
    expect(w.findAll('[data-testid=chapter-mark]')).toHaveLength(1)  // the chapter at 0 needs no divider
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'v' }))
    await tick()
    expect(w.find('[data-testid=ab-btn]').classes()).toContain('on')
    w.unmount()
  })
  it('remembers speed per device', async () => {
    localStorage.clear()
    const w = mount(VideoPlayer, { props: base, attachTo: document.body })
    window.dispatchEvent(new KeyboardEvent('keydown', { key: '>' }))
    await tick()
    expect(JSON.parse(localStorage.getItem('oly.player')!).rate).toBe(1.25)
    w.unmount()
  })
})
