import { beforeEach, describe, expect, it } from 'vitest'
import { applyTheme, cycleTheme, setTheme, theme } from './theme'

describe('theme', () => {
  beforeEach(() => { localStorage.clear(); applyTheme('auto') })
  it('auto leaves the attribute off so the system decides', () => {
    expect(document.documentElement.hasAttribute('data-theme')).toBe(false)
  })
  it('forces and persists a choice', () => {
    setTheme('light')
    expect(document.documentElement.getAttribute('data-theme')).toBe('light')
    expect(localStorage.getItem('oly.theme')).toBe('light')
    setTheme('auto')
    expect(localStorage.getItem('oly.theme')).toBeNull()
  })
  it('cycles auto, light, dark', () => {
    cycleTheme(); expect(theme.value).toBe('light')
    cycleTheme(); expect(theme.value).toBe('dark')
    cycleTheme(); expect(theme.value).toBe('auto')
  })
})
