/** What the "speak" shortcut reads: the selected text, else the hovered word, else the current subtitle line. */
export type LineSource = () => string | null
let sources: LineSource[] = []

/** The player registers its current English line while it is mounted. Returns the unregister function. */
export function registerLineSource(fn: LineSource): () => void {
  sources.push(fn)
  return () => { sources = sources.filter((s) => s !== fn) }
}

export function resolveSpeakTarget(selection: string, hovered: string | null): string | null {
  if (selection.trim()) return selection
  if (hovered) return hovered
  for (let i = sources.length - 1; i >= 0; i--) { const line = sources[i](); if (line) return line }
  return null
}

const isTyping = (el: EventTarget | null): boolean => {
  const e = el as HTMLElement | null
  return !!e && (['INPUT', 'TEXTAREA', 'SELECT'].includes(e.tagName) || e.isContentEditable)
}

/** Install the global `Shift+S` shortcut (plain `S` belongs to the player's subtitle-mode cycle) and hover tracking. Returns the cleanup function. */
export function installSpeakShortcut(speak: (text: string) => void): () => void {
  // Keep the element, not its text: when the cue changes the word span is removed from the DOM, and a word that is no longer on
  // screen must not be spoken (the pointer did not move, so no new pointerover clears it).
  let hovered: Element | null = null
  const over = (e: PointerEvent): void => { hovered = (e.target as Element | null)?.closest?.('.w') ?? null }
  const key = (e: KeyboardEvent): void => {
    if (e.key.toLowerCase() !== 's' || e.ctrlKey || e.metaKey || e.altKey || !e.shiftKey || e.repeat || isTyping(e.target)) return
    if ((e.target as HTMLElement | null)?.closest?.('[data-no-shortcuts]')) return
    const text = resolveSpeakTarget(window.getSelection()?.toString() ?? '', hovered?.isConnected ? hovered.textContent?.trim() || null : null)
    if (text) { e.preventDefault(); speak(text) }
  }
  window.addEventListener('pointerover', over, true)
  window.addEventListener('keydown', key)
  return () => { window.removeEventListener('pointerover', over, true); window.removeEventListener('keydown', key) }
}
