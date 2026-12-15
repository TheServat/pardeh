import { activeCues, type Cue } from './cues'

export interface SubtitlePrefs {
  showFa: boolean; showEn: boolean; size: number /* percent of base */; bottom: number /* percent from bottom */
  faFirst: boolean
  /** Legibility treatment: a dark box behind each line, a soft outline shadow only, or the box at low strength. */
  look: SubtitleLook
}
export type SubtitleLook = 'box' | 'shadow' | 'soft'
export const LOOKS: readonly SubtitleLook[] = ['box', 'soft', 'shadow']
export const defaultPrefs = (): SubtitlePrefs => ({ showFa: true, showEn: true, size: 100, bottom: 8, faFirst: true, look: 'box' })

/** The four subtitle modes the player menu offers; the two flags stay the stored truth. */
export type SubMode = 'dual' | 'en' | 'fa' | 'off'
export const subMode = (p: Pick<SubtitlePrefs, 'showFa' | 'showEn'>): SubMode => (p.showFa && p.showEn ? 'dual' : p.showEn ? 'en' : p.showFa ? 'fa' : 'off')
export const modeFlags = (m: SubMode): Pick<SubtitlePrefs, 'showFa' | 'showEn'> => ({ showFa: m === 'dual' || m === 'fa', showEn: m === 'dual' || m === 'en' })

export interface Line { lang: 'fa' | 'en'; text: string; dir: 'rtl' | 'ltr' }

// A left-to-right run inside Persian text: Latin words, numbers and the math between them
// ("w1 x1 + w2x2 + b", "ReLU(z)", "0.4 * 2"). Starts and ends on a letter, digit or closing bracket.
const LTR_RUN = /[A-Za-z0-9][A-Za-z0-9 +\-*/=^().,:%_'’]*[A-Za-z0-9)%]|[A-Za-z]/g
const LRI = '\u2066'
const PDI = '\u2069'

/** One paragraph (the stored two-line split is the source language's, not the translation's). */
export function flatten(text: string): string {
  return text.replace(/\s*\n\s*/g, ' ').trim()
}

/** Wrap left-to-right runs in bidi isolates so they keep their order inside right-to-left text. */
export function isolateLtr(text: string): string {
  return text.replace(LTR_RUN, (run) => (/[A-Za-z]/.test(run) || /[+*/=^]/.test(run) ? LRI + run + PDI : run))
}

/** What the overlay should display at time t, honouring toggles and order (pure, testable). */
export function visibleLines(fa: Cue[], en: Cue[], t: number, prefs: SubtitlePrefs): Line[] {
  const f: Line[] = prefs.showFa
    ? activeCues(fa, t).map((c) => ({ lang: 'fa', text: isolateLtr(flatten(c.text)), dir: 'rtl' }))
    : []
  const e: Line[] = prefs.showEn ? activeCues(en, t).map((c) => ({ lang: 'en', text: flatten(c.text), dir: 'ltr' })) : []
  return prefs.faFirst ? [...f, ...e] : [...e, ...f]
}

export function clampPrefs(p: Partial<SubtitlePrefs>): SubtitlePrefs {
  const d = defaultPrefs()
  const n = (v: unknown, lo: number, hi: number, def: number) => (typeof v === 'number' && Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : def)
  return {
    showFa: typeof p.showFa === 'boolean' ? p.showFa : d.showFa, showEn: typeof p.showEn === 'boolean' ? p.showEn : d.showEn,
    size: n(p.size, 50, 250, d.size), bottom: n(p.bottom, 0, 70, d.bottom), faFirst: typeof p.faFirst === 'boolean' ? p.faFirst : d.faFirst,
    look: LOOKS.includes(p.look as SubtitleLook) ? (p.look as SubtitleLook) : d.look,
  }
}
