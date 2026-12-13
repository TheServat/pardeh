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
    const [fa, en] = w.findAll('[data-testid="subs-menu"] input[type=checkbox]')
    await fa.setValue(false)
    expect(w.findAll('.subs .line').map((l) => l.text())).toEqual(['Hello world'])
    await en.setValue(false)
    expect(w.findAll('.subs .line')).toHaveLength(0)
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
