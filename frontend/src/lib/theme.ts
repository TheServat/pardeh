import { ref } from 'vue'

/** Colour theme choice: follow the system, or force light or dark. Persisted per device; applied as `data-theme` on <html>. */
export type ThemeChoice = 'auto' | 'light' | 'dark'
const KEY = 'oly.theme'
const ORDER: ThemeChoice[] = ['auto', 'light', 'dark']

function read(): ThemeChoice {
  try { const v = localStorage.getItem(KEY); return v === 'light' || v === 'dark' ? v : 'auto' } catch { return 'auto' }
}
export const theme = ref<ThemeChoice>(read())

/** Apply a choice to the document ('auto' removes the attribute so the media query decides). */
export function applyTheme(choice: ThemeChoice = theme.value): void {
  theme.value = choice
  const root = document.documentElement
  if (choice === 'auto') root.removeAttribute('data-theme'); else root.setAttribute('data-theme', choice)
  const meta = document.querySelector('meta[name=theme-color]')
  if (meta) meta.setAttribute('content', getComputedStyle(root).getPropertyValue('--bg').trim() || '#0e0c24')
}
export function setTheme(choice: ThemeChoice): void {
  try { if (choice === 'auto') localStorage.removeItem(KEY); else localStorage.setItem(KEY, choice) } catch { /* private mode: not persisted */ }
  applyTheme(choice)
}
export const cycleTheme = (): void => setTheme(ORDER[(ORDER.indexOf(theme.value) + 1) % ORDER.length])
