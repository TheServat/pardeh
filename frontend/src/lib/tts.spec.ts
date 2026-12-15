import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  accentsAvailable, chooseVoice, createSpeech, detectEngine, domMediaPauser, estimateMs, speakable, webEngine,
  type SpeechEngine, type VoiceInfo,
} from './tts'
import type { SpeechPrefs } from './prefs'

const V = (id: string, lang: string, name = id): VoiceInfo => ({ id, name, lang })
const ZIRA = V('zira', 'en-US', 'Zira'), HAZEL = V('hazel', 'en-GB', 'Hazel'), FA = V('dariush', 'fa-IR', 'Dariush')
const PREFS: SpeechPrefs = { voice: '', rate: 1, accent: '', pauseVideo: false }

describe('voice choice', () => {
  it('offers only English voices', () => { expect(chooseVoice([FA], PREFS).voice).toBeNull() })
  it('uses an explicit voice when installed, else falls back', () => {
    expect(chooseVoice([ZIRA, HAZEL], { ...PREFS, voice: 'hazel' }).voice).toBe(HAZEL)
    expect(chooseVoice([ZIRA], { ...PREFS, voice: 'gone' }).voice).toBeNull()
  })
  it('prefers the accent, and still asks for it when no voice matches', () => {
    expect(chooseVoice([ZIRA, HAZEL], { ...PREFS, accent: 'gb' }).voice).toBe(HAZEL)
    expect(chooseVoice([ZIRA], { ...PREFS, accent: 'gb' })).toEqual({ voice: null, lang: 'en-GB' })
  })
  it('reports which accents exist', () => { expect(accentsAvailable([ZIRA, FA])).toEqual({ us: true, gb: false }) })
})

describe('text', () => {
  it('collapses whitespace, drops bidi marks and bounds the length', () => {
    expect(speakable('  hello \n world\u2066 ')).toBe('hello world')
    expect(speakable('x'.repeat(2000))!.length).toBe(600)
    expect(speakable('   ')).toBeNull(); expect(speakable(undefined)).toBeNull()
  })
  it('estimates a longer time for longer, slower speech', () => {
    expect(estimateMs('one two three four', 0.5)).toBeGreaterThan(estimateMs('one two three four', 2))
  })
})

/** An engine that records calls and lets a test finish an utterance by hand. */
function fakeEngine(voices: VoiceInfo[] = [ZIRA, HAZEL]) {
  const ends: (() => void)[] = []; const spoken: { text: string; opts: unknown }[] = []
  const engine: SpeechEngine = {
    kind: 'web', voices: async () => voices,
    speak: (text, opts, onEnd) => { spoken.push({ text, opts }); ends.push(onEnd) },
    cancel: vi.fn(),
  }
  return { engine, ends, spoken }
}
const speechWith = (fe: ReturnType<typeof fakeEngine> | null, over: Partial<SpeechPrefs> = {}, media = { pause: vi.fn(), resume: vi.fn() }) => ({
  media, speech: createSpeech({ engine: async () => fe?.engine ?? null, prefs: () => ({ ...PREFS, ...over }), media }),
})

describe('speech controller', () => {
  it('speaks with the chosen voice and rate, then clears its state', async () => {
    const fe = fakeEngine(); const { speech } = speechWith(fe, { accent: 'gb', rate: 1.5 })
    await speech.speak('Hello there', 'k1')
    expect(fe.spoken[0]).toEqual({ text: 'Hello there', opts: { voice: HAZEL, lang: 'en-GB', rate: 1.5 } })
    expect(speech.speakingKey.value).toBe('k1')
    fe.ends[0](); expect(speech.speakingKey.value).toBeNull()
  })

  it('a new utterance replaces the previous; the late end of the old one is ignored', async () => {
    const fe = fakeEngine(); const { speech } = speechWith(fe)
    await speech.speak('first', 'a'); await speech.speak('second', 'b')
    expect(speech.speakingKey.value).toBe('b')
    fe.ends[0]()                                       // the cancelled one reports its end late
    expect(speech.speakingKey.value).toBe('b')
    fe.ends[1](); expect(speech.speakingKey.value).toBeNull()
  })

  it('pressing the same button again stops it', async () => {
    const fe = fakeEngine(); const { speech } = speechWith(fe)
    await speech.speak('hello', 'a'); await speech.speak('hello', 'a')
    expect(fe.spoken).toHaveLength(1); expect(fe.engine.cancel).toHaveBeenCalled(); expect(speech.speakingKey.value).toBeNull()
  })

  it('pauses the video only when enabled, and resumes it at the end', async () => {
    const off = speechWith(fakeEngine(), { pauseVideo: false }); await off.speech.speak('hi')
    expect(off.media.pause).not.toHaveBeenCalled()
    const fe = fakeEngine(); const on = speechWith(fe, { pauseVideo: true })
    await on.speech.speak('hi'); expect(on.media.pause).toHaveBeenCalledTimes(1)
    fe.ends[0](); expect(on.media.resume).toHaveBeenCalledTimes(1)
  })

  it('does not resume the video while a newer utterance still speaks', async () => {
    const fe = fakeEngine(); const { speech, media } = speechWith(fe, { pauseVideo: true })
    await speech.speak('one', 'a'); await speech.speak('two', 'b')
    fe.ends[0](); expect(media.resume).not.toHaveBeenCalled()
    fe.ends[1](); expect(media.resume).toHaveBeenCalledTimes(1)
  })

  it('degrades quietly without a voice', async () => {
    const none = speechWith(null); await none.speech.speak('hello')
    expect(none.speech.available.value).toBe(false); expect(none.speech.ready.value).toBe(true)
    const nofa = speechWith(fakeEngine([FA])); await nofa.speech.speak('hello')
    expect(nofa.speech.available.value).toBe(false)
  })

  it('Settings can test unsaved values', async () => {
    const fe = fakeEngine(); const { speech } = speechWith(fe)
    await speech.speak('test', 'x', { ...PREFS, voice: 'hazel', rate: 0.7 })
    expect(fe.spoken[0].opts).toEqual({ voice: HAZEL, lang: 'en-GB', rate: 0.7 })
  })

  it('ignores empty text and detects the engine once for concurrent callers', async () => {
    const detect = vi.fn(async () => fakeEngine().engine)
    const speech = createSpeech({ engine: detect, prefs: () => PREFS, media: { pause: vi.fn(), resume: vi.fn() } })
    await speech.speak('  '); expect(detect).not.toHaveBeenCalled()
    await Promise.all([speech.speak('a'), speech.speak('b'), speech.load()]); expect(detect).toHaveBeenCalledTimes(1)
  })
})

/** A minimal speechSynthesis double. */
function fakeSynth(voices: { voiceURI: string; name: string; lang: string }[]) {
  const listeners: Record<string, () => void> = {}
  const utterances: { text: string; lang: string; rate: number; voice?: unknown; onend?: () => void; onerror?: () => void }[] = []
  const synth = {
    getVoices: () => voices, cancel: vi.fn(), speak: vi.fn((u) => utterances.push(u)),
    addEventListener: (n: string, f: () => void) => { listeners[n] = f }, removeEventListener: vi.fn(),
  }
  return { synth: synth as unknown as SpeechSynthesis, listeners, utterances, setVoices: (v: typeof voices) => { voices.splice(0, voices.length, ...v) } }
}

describe('web engine', () => {
  beforeEach(() => {
    vi.stubGlobal('SpeechSynthesisUtterance', class { constructor(public text: string) {} lang = ''; rate = 1; voice: unknown; onend?: () => void; onerror?: () => void })
  })
  afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); delete (window as { __TAURI__?: unknown }).__TAURI__ })

  it('waits for voices that load late', async () => {
    const f = fakeSynth([]); const engine = webEngine(f.synth)
    const pending = engine.voices()
    f.setVoices([{ voiceURI: 'z', name: 'Zira', lang: 'en-US' }]); f.listeners.voiceschanged()
    expect(await pending).toEqual([{ id: 'z', name: 'Zira', lang: 'en-US' }])
  })

  it('cancels before speaking, applies voice and rate, and ignores a cancelled utterance', () => {
    const f = fakeSynth([{ voiceURI: 'z', name: 'Zira', lang: 'en-US' }]); const engine = webEngine(f.synth)
    const ended = vi.fn()
    engine.speak('one', { voice: { id: 'z', name: 'Zira', lang: 'en-US' }, lang: 'en-US', rate: 1.2 }, ended)
    engine.speak('two', { voice: null, lang: 'en', rate: 1 }, ended)
    expect(f.synth.cancel).toHaveBeenCalledTimes(2)
    expect(f.utterances[0]).toMatchObject({ text: 'one', rate: 1.2, lang: 'en-US' }); expect(f.utterances[0].voice).toBeTruthy()
    f.utterances[0].onend?.(); expect(ended).not.toHaveBeenCalled()   // superseded
    f.utterances[1].onerror?.(); expect(ended).toHaveBeenCalledTimes(1)
  })

  it('falls back to the shell engine when the webview has no English voice', async () => {
    const invoke = vi.fn(async (cmd: string) => (cmd === 'tts_status' ? { available: true } : []))
    ;(window as { __TAURI__?: unknown }).__TAURI__ = { core: { invoke } }
    vi.useFakeTimers()
    const p = detectEngine(fakeSynth([]).synth)
    await vi.advanceTimersByTimeAsync(1600)
    expect((await p)?.kind).toBe('shell')
  })

  it('has no engine without speechSynthesis voices or a shell', async () => {
    vi.useFakeTimers()
    const p = detectEngine(fakeSynth([]).synth); await vi.advanceTimersByTimeAsync(1600)
    expect(await p).toBeNull()
    expect(await detectEngine(undefined)).toBeNull()
  })
})

describe('media pauser', () => {
  it('resumes only the videos it paused', () => {
    document.body.innerHTML = '<video id="a"></video><video id="b"></video>'
    const [a, b] = [...document.querySelectorAll('video')]
    Object.defineProperty(a, 'paused', { value: false, configurable: true }); Object.defineProperty(b, 'paused', { value: true, configurable: true })
    const pauseA = vi.fn(() => Object.defineProperty(a, 'paused', { value: true, configurable: true })); a.pause = pauseA
    const playA = vi.fn(async () => undefined); a.play = playA; const playB = vi.fn(async () => undefined); b.play = playB
    const pauser = domMediaPauser(); pauser.pause(); pauser.resume()
    expect(pauseA).toHaveBeenCalled(); expect(playA).toHaveBeenCalled(); expect(playB).not.toHaveBeenCalled()
  })
})
