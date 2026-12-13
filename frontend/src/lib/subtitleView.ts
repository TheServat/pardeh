import { activeCues, type Cue } from './cues'

export interface SubtitlePrefs {
  showFa: boolean; showEn: boolean; size: number /* percent of base */; bottom: number /* percent from bottom */
  faFirst: boolean
}
export const defaultPrefs = (): SubtitlePrefs => ({ showFa: true, showEn: true, size: 100, bottom: 8, faFirst: true })

export interface Line { lang: 'fa' | 'en'; text: string; dir: 'rtl' | 'ltr' }

/** What the overlay should display at time t, honouring toggles and order (pure, testable). */
export function visibleLines(fa: Cue[], en: Cue[], t: number, prefs: SubtitlePrefs): Line[] {
  const f: Line[] = prefs.showFa ? activeCues(fa, t).map((c) => ({ lang: 'fa', text: c.text, dir: 'rtl' })) : []
  const e: Line[] = prefs.showEn ? activeCues(en, t).map((c) => ({ lang: 'en', text: c.text, dir: 'ltr' })) : []
  return prefs.faFirst ? [...f, ...e] : [...e, ...f]
}

export function clampPrefs(p: Partial<SubtitlePrefs>): SubtitlePrefs {
  const d = defaultPrefs()
  const n = (v: unknown, lo: number, hi: number, def: number) => (typeof v === 'number' && Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : def)
  return {
    showFa: typeof p.showFa === 'boolean' ? p.showFa : d.showFa, showEn: typeof p.showEn === 'boolean' ? p.showEn : d.showEn,
    size: n(p.size, 50, 250, d.size), bottom: n(p.bottom, 0, 70, d.bottom), faFirst: typeof p.faFirst === 'boolean' ? p.faFirst : d.faFirst,
  }
}
