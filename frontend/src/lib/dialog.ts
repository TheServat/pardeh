import { nextTick, onBeforeUnmount, watch, type Ref } from 'vue'

const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])'

/** Visible, tabbable elements of a container, in DOM order. */
export const focusables = (root: HTMLElement): HTMLElement[] =>
  [...root.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((el) => !el.hasAttribute('hidden') && el.getAttribute('aria-hidden') !== 'true')

/** Where Tab should go from the current element: wraps at both ends so focus never leaves the dialog. */
export function trapTarget(items: HTMLElement[], current: Element | null, shift: boolean): HTMLElement | null {
  if (!items.length) return null
  const i = current ? items.indexOf(current as HTMLElement) : -1
  if (shift) return i <= 0 ? items[items.length - 1] : null
  return i === items.length - 1 ? items[0] : null
}

/**
 * Modal behaviour for a panel: moves focus in when it opens (`initial` selector or the first control), keeps Tab inside,
 * closes on Escape and gives focus back to whatever opened it. The listener is removed with the component.
 */
export function useModal(open: Ref<boolean>, panel: Ref<HTMLElement | undefined>, close: () => void, initial?: string): void {
  let opener: Element | null = null
  const onKey = (e: KeyboardEvent): void => {
    const el = panel.value
    if (!open.value || !el) return
    if (e.key === 'Escape') { e.stopPropagation(); close(); return }
    if (e.key !== 'Tab') return
    const next = trapTarget(focusables(el), document.activeElement, e.shiftKey)
    if (next) { e.preventDefault(); next.focus() }
    else if (!el.contains(document.activeElement)) { e.preventDefault(); focusables(el)[0]?.focus() }
  }
  watch(open, async (o) => {
    if (o) {
      opener = document.activeElement
      document.addEventListener('keydown', onKey, true)
      await nextTick()
      const el = panel.value
      const first = (initial ? el?.querySelector<HTMLElement>(initial) : null) ?? (el ? focusables(el)[0] : undefined)
      first?.focus()
    } else {
      document.removeEventListener('keydown', onKey, true)
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
      opener = null
    }
  }, { flush: 'post' })
  onBeforeUnmount(() => document.removeEventListener('keydown', onKey, true))
}
