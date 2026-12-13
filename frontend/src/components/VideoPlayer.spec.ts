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
    await w.find('button[title="C"]').trigger('click')
    expect(w.findAll('.subs .line').map((l) => l.text())).toEqual(['Hello world'])
    await w.find('button[title="E"]').trigger('click')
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
