import { afterEach, describe, expect, it } from 'vitest'
import { locale } from '../i18n'
import { formatWhen } from './dates'

describe('formatWhen', () => {
  afterEach(() => { locale.value = 'fa' })

  it('is empty without a timestamp', () => {
    expect(formatWhen(null)).toBe('')
    expect(formatWhen(0)).toBe('')
  })

  it('uses the Solar Hijri calendar with Persian digits in fa', () => {
    locale.value = 'fa'
    const out = formatWhen(1_700_000_000)  // 2023-11-14 22:13 UTC = 1402/8/23 01:43 Tehran
    expect(out).toContain('۱۴۰۲')
  })

  it('uses the system format in en', () => {
    locale.value = 'en'
    expect(formatWhen(1_700_000_000)).toBe(new Date(1_700_000_000_000).toLocaleString())
  })
})
