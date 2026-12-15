/**
 * Pronunciation through the operating system's own voices.
 *  - Web engine: `speechSynthesis` (WebView2 on Windows, WKWebView on macOS, any browser).
 *  - Shell engine: the desktop shell's `tts_*` commands (Linux, where WebKitGTK has no speechSynthesis).
 * Only English voices are offered. A new request always cancels the previous one; a late event of a cancelled
 * utterance is ignored by a sequence number, so it can never clear or overwrite the state of the newer one.
 */
import { computed, ref } from 'vue'
import { inDesktopShell, shellInvoke } from './desktop'
import type { Accent, SpeechPrefs } from './prefs'

export interface VoiceInfo { id: string; name: string; lang: string }
export interface SpeakOptions { voice: VoiceInfo | null; lang: string; rate: number }
export interface SpeechEngine {
  readonly kind: 'web' | 'shell'
  voices(): Promise<VoiceInfo[]>
  /** Start speaking; `onEnd` runs once when it ends or fails (never for a cancel the engine itself caused). */
  speak(text: string, opts: SpeakOptions, onEnd: () => void): void
  cancel(): void
}

export const MAX_SPEECH_CHARS = 600
const norm = (lang: string): string => lang.replace('_', '-').toLowerCase()
export const isEnglish = (v: VoiceInfo): boolean => /^en([-_]|$)/i.test(v.lang)
const ACCENT_LANG: Record<Exclude<Accent, ''>, string> = { us: 'en-us', gb: 'en-gb' }

/** Collapse whitespace and bound the length; null when nothing is left to say. */
export function speakable(text: string | null | undefined): string | null {
  const s = (text ?? '').replace(/[\u2066-\u2069\u200e\u200f]/g, '').replace(/\s+/g, ' ').trim().slice(0, MAX_SPEECH_CHARS)
  return s || null
}

export const englishVoices = (all: VoiceInfo[]): VoiceInfo[] => all.filter(isEnglish)
export const accentsAvailable = (all: VoiceInfo[]): Record<'us' | 'gb', boolean> => ({
  us: all.some((v) => norm(v.lang) === 'en-us'), gb: all.some((v) => norm(v.lang) === 'en-gb'),
})

/** Which voice and language tag to use. An explicit, still-installed voice wins, then the accent, then the system default. */
export function chooseVoice(all: VoiceInfo[], prefs: Pick<SpeechPrefs, 'voice' | 'accent'>): { voice: VoiceInfo | null; lang: string } {
  const english = englishVoices(all)
  const explicit = prefs.voice ? english.find((v) => v.id === prefs.voice) : undefined
  if (explicit) return { voice: explicit, lang: explicit.lang }
  if (prefs.accent) {
    const want = ACCENT_LANG[prefs.accent]
    const match = english.find((v) => norm(v.lang) === want)
    return { voice: match ?? null, lang: want === 'en-gb' ? 'en-GB' : 'en-US' }
  }
  return { voice: null, lang: 'en' }
}

// ---- engines -----------------------------------------------------------------------------------------------------
export function webEngine(synth: SpeechSynthesis): SpeechEngine {
  let current: SpeechSynthesisUtterance | null = null  // referenced so it is not garbage collected before it ends
  const toInfo = (v: SpeechSynthesisVoice): VoiceInfo => ({ id: v.voiceURI, name: v.name, lang: v.lang })
  return {
    kind: 'web',
    voices: () => new Promise((resolve) => {
      const now = synth.getVoices()
      if (now.length) return resolve(now.map(toInfo))
      // Chromium-based webviews load voices asynchronously; wait briefly, then report what exists.
      const done = (): void => { synth.removeEventListener?.('voiceschanged', done); clearTimeout(timer); resolve(synth.getVoices().map(toInfo)) }
      const timer = setTimeout(done, 1500)
      synth.addEventListener?.('voiceschanged', done)
    }),
    speak(text, opts, onEnd) {
      synth.cancel()
      const u = new SpeechSynthesisUtterance(text)
      u.lang = opts.lang
      u.rate = opts.rate
      if (opts.voice) { const v = synth.getVoices().find((x) => x.voiceURI === opts.voice!.id); if (v) u.voice = v }
      u.onend = u.onerror = () => { if (current === u) { current = null; onEnd() } }
      current = u
      synth.speak(u)
    },
    cancel() { current = null; synth.cancel() },
  }
}

/** Spoken-length estimate for the shell engine, which cannot tell us when the process ends. */
export const estimateMs = (text: string, rate: number): number => Math.max(800, (text.split(/\s+/).length * 420) / Math.max(rate, 0.5) + 300)

export function shellEngine(): SpeechEngine {
  let timer: ReturnType<typeof setTimeout> | undefined
  return {
    kind: 'shell',
    voices: () => shellInvoke<VoiceInfo[]>('tts_voices').catch(() => []),
    speak(text, opts, onEnd) {
      clearTimeout(timer)
      timer = setTimeout(onEnd, estimateMs(text, opts.rate))
      shellInvoke('tts_speak', { text, rate: opts.rate, voice: opts.voice?.id ?? null }).catch(() => { clearTimeout(timer); onEnd() })
    },
    cancel() { clearTimeout(timer); void shellInvoke('tts_stop').catch(() => undefined) },
  }
}

/** The first engine that can actually speak: the web API if it has voices, else the shell's. */
export async function detectEngine(synth: SpeechSynthesis | undefined = typeof speechSynthesis !== 'undefined' ? speechSynthesis : undefined): Promise<SpeechEngine | null> {
  if (synth) {
    const web = webEngine(synth)
    if ((await web.voices()).some(isEnglish)) return web
  }
  if (inDesktopShell()) {
    const status = await shellInvoke<{ available: boolean }>('tts_status').catch(() => ({ available: false }))
    if (status.available) return shellEngine()
  }
  return null
}

// ---- media pausing -------------------------------------------------------------------------------------------------
export interface MediaPauser { pause(): void; resume(): void }
/** Pauses the videos that are playing and resumes exactly those (never one the user paused by hand meanwhile). */
export function domMediaPauser(doc: Document = document): MediaPauser {
  let held: HTMLMediaElement[] = []
  return {
    pause() {
      if (held.length) return
      held = [...doc.querySelectorAll('video')].filter((v) => !v.paused && !v.ended)
      held.forEach((v) => v.pause())
    },
    resume() { const list = held; held = []; list.forEach((v) => { if (v.paused) void v.play().catch(() => undefined) }) },
  }
}

// ---- controller ----------------------------------------------------------------------------------------------------
export interface SpeechDeps { engine: () => Promise<SpeechEngine | null>; prefs: () => SpeechPrefs; media: MediaPauser }

export function createSpeech(deps: SpeechDeps) {
  const engine = ref<SpeechEngine | null>(null)
  const voices = ref<VoiceInfo[]>([])
  const ready = ref(false)
  const speakingKey = ref<string | null>(null)
  let seq = 0
  let loading: Promise<void> | null = null

  /** Detect the engine and list voices once; concurrent callers share the same detection. */
  function load(): Promise<void> {
    loading ??= (async () => {
      engine.value = await deps.engine()
      voices.value = engine.value ? englishVoices(await engine.value.voices()) : []
      ready.value = true
    })()
    return loading
  }
  const available = computed(() => ready.value && !!engine.value && voices.value.length > 0)

  function stop(): void {
    seq++
    engine.value?.cancel()
    speakingKey.value = null
    deps.media.resume()
  }

  /** Speak `text`. A second call with the same `key` while it speaks stops it (the button acts as a toggle). */
  async function speak(text: string | null | undefined, key: string | null = null, override?: SpeechPrefs): Promise<void> {
    const line = speakable(text)
    if (!line) return
    if (key !== null && speakingKey.value === key) return stop()
    await load()
    const eng = engine.value
    if (!eng || !voices.value.length) return
    const mine = ++seq                                   // anything older than this is now stale
    const p = override ?? deps.prefs()                   // Settings tests with values not saved yet
    const { voice, lang } = chooseVoice(voices.value, p)
    if (p.pauseVideo) deps.media.pause()
    speakingKey.value = key ?? '*'
    eng.speak(line, { voice, lang, rate: p.rate }, () => {
      if (mine !== seq) return                           // a newer utterance owns the state
      speakingKey.value = null
      deps.media.resume()
    })
  }
  return { engine, voices, ready, available, speakingKey, load, speak, stop }
}
export type Speech = ReturnType<typeof createSpeech>
