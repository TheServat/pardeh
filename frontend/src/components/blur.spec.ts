import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { blurKeyAction, loadBlur, revealHeld, saveBlur } from '../lib/blur'
import TranscriptPanel from './TranscriptPanel.vue'
import VideoPlayer from './VideoPlayer.vue'

const tick = () => new Promise((r) => setTimeout(r, 40))
const base = { src: '/x.mp4', startAt: 0, hasPrev: false, hasNext: false, autoplay: false, fa: [{ start: 0, end: 5, text: 'سلام' }], en: [{ start: 0, end: 5, text: 'Hello' }] }

describe('blur key and storage', () => {
  it('H reveals, Shift+H toggles once, modifiers are ignored', () => {
    const e = { shiftKey: false, repeat: false }
    expect(blurKeyAction({ key: 'h', ...e })).toBe('reveal')
    expect(blurKeyAction({ key: 'H', shiftKey: true, repeat: false })).toBe('toggle')
    expect(blurKeyAction({ key: 'H', shiftKey: true, repeat: true })).toBeNull()
    expect(blurKeyAction({ key: 'h', ...e, ctrlKey: true })).toBeNull()
    expect(blurKeyAction({ key: 'x', ...e })).toBeNull()
  })
  it('is stored per video', () => {
    localStorage.clear()
    saveBlur(1, true)
    expect([loadBlur(1), loadBlur(2)]).toEqual([true, false])
    saveBlur(1, false)
    expect(loadBlur(1)).toBe(false)
  })
})

describe('blurred Persian line', () => {
  beforeEach(() => { localStorage.clear(); revealHeld.value = false; vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined) })
  it('blurs only the Persian line in the overlay and reveals it while H is held', async () => {
    const w = mount(VideoPlayer, { props: { ...base, blurFa: true }, attachTo: document.body })
    await tick()
    expect(w.find('.line.fa').classes()).toContain('blur')
    expect(w.find('.line.en').classes()).not.toContain('blur')
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'h' })); await tick()
    expect(w.find('.subs').classes()).toContain('reveal')
    window.dispatchEvent(new KeyboardEvent('keyup', { key: 'h' })); await tick()
    expect(w.find('.subs').classes()).not.toContain('reveal')
    w.unmount()
  })
  it('asks the parent to toggle with Shift+H and from the CC menu', async () => {
    const w = mount(VideoPlayer, { props: base, attachTo: document.body })
    await tick()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'H', shiftKey: true })); await tick()
    expect(w.emitted('blurFa')![0]).toEqual([true])
    await w.find('button[aria-expanded]').trigger('click')
    await w.find('[data-testid=blur-toggle]').setValue(true)
    expect(w.emitted('blurFa')![1]).toEqual([true])
    w.unmount()
  })
  it('blurs the Persian text in the transcript too', () => {
    const rows = [{ key: 0, start: 0, end: 2, en: 'Hello', fa: 'سلام', enIndex: 0, faIndexes: [0] }]
    const w = mount(TranscriptPanel, { props: { rows, time: 0, bookmarks: [], collapsed: false, canEditFa: true, blurFa: true } })
    expect(w.find('.tr-fa').classes()).toContain('blur')
    expect(mount(TranscriptPanel, { props: { rows, time: 0, bookmarks: [], collapsed: false, canEditFa: true } }).find('.tr-fa').classes()).not.toContain('blur')
  })
})
