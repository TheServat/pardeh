import { afterEach, describe, expect, it, vi } from 'vitest'
import { installSpeakShortcut, registerLineSource, resolveSpeakTarget } from './speakTarget'

afterEach(() => { document.body.innerHTML = ''; window.getSelection()?.removeAllRanges() })

describe('speak target', () => {
  it('prefers the selection, then the hovered word, then the current line', () => {
    const off = registerLineSource(() => 'the line')
    expect(resolveSpeakTarget('picked', 'hover')).toBe('picked')
    expect(resolveSpeakTarget('  ', 'hover')).toBe('hover')
    expect(resolveSpeakTarget('', null)).toBe('the line')
    off(); expect(resolveSpeakTarget('', null)).toBeNull()
  })
})

describe('Shift+S shortcut', () => {
  const press = (target: EventTarget = document.body, init: KeyboardEventInit = {}) => target.dispatchEvent(new KeyboardEvent('keydown', { key: 'S', shiftKey: true, bubbles: true, ...init }))
  it('speaks the hovered word and ignores typing and modifier combinations', () => {
    document.body.innerHTML = '<span class="w">hello</span><input id="i">'
    const speak = vi.fn(); const off = installSpeakShortcut(speak)
    document.querySelector('.w')!.dispatchEvent(new PointerEvent('pointerover', { bubbles: true }))
    press(); expect(speak).toHaveBeenCalledWith('hello')
    speak.mockClear()
    press(document.getElementById('i')!); press(document.body, { ctrlKey: true }); press(document.body, { repeat: true })
    press(document.body, { shiftKey: false }); expect(speak).not.toHaveBeenCalled()  // plain S is the player's subtitle-mode key
    expect(speak).not.toHaveBeenCalled()
    off(); press(); expect(speak).not.toHaveBeenCalled()
  })
  it('does nothing when there is nothing to say', () => {
    const speak = vi.fn(); const off = installSpeakShortcut(speak); press(); expect(speak).not.toHaveBeenCalled(); off()
  })
  it('does not speak a hovered word that has left the DOM (the cue changed under a still pointer)', () => {
    document.body.innerHTML = '<span class="w">gone</span>'
    const speak = vi.fn(); const off = installSpeakShortcut(speak)
    document.querySelector('.w')!.dispatchEvent(new PointerEvent('pointerover', { bubbles: true }))
    document.body.innerHTML = ''
    press(); expect(speak).not.toHaveBeenCalled(); off()
  })
})
