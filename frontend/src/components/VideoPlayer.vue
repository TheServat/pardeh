<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { locale, t } from '../i18n'
import { cueJump, formatTime, type Cue } from '../lib/cues'
import { clampTime, controlsVisible, hoverTime, percent } from '../lib/playerLogic'
import { clampPrefs, LOOKS, modeFlags, subMode, visibleLines, type SubMode, type SubtitlePrefs } from '../lib/subtitleView'
import { averageColor, easeColor, glowCss } from '../lib/ambient'
import { abLoop, abPress, AB_EMPTY, autoPauseStep, currentCue, loopSeek, type AbState, type Loop, type PauseState } from '../lib/loop'
import { formatOffset, stepOffset } from '../lib/offset'
import { blurKeyAction, revealHeld } from '../lib/blur'
import { bindMediaSession } from '../lib/mediaSession'
import { SLEEP_CHOICES, sleepElapsed, sleepMinutesLeft, startSleep, type SleepChoice, type SleepTimer } from '../lib/sleep'
import { tileStyle } from '../lib/sprite'
import Icon from './Icon.vue'
import { speech } from '../lib/speech'
import { registerLineSource } from '../lib/speakTarget'
import { statusOf } from '../lib/wordStatus'
import { modalOpen } from '../lib/modalState'
import { plain, tokenize } from '../lib/words'
import type { Bookmark, SpriteInfo, WordPick } from '../learningTypes'
import type { Chapter } from '../types'

/*
 * The player. Everything on screen is built from the video and two cue lists; the page owns the data (word card, bookmarks, offsets).
 * Design notes: controls and the title bar fade together after 2.5 s of stillness (opacity + transform only); the scrubber moves with
 * transforms; subtitles live inside the player root so they survive fullscreen; sizes follow the player width (container units), so
 * the same CSS serves the small column, theatre mode, fullscreen and phones.
 */
const props = defineProps<{ src: string; poster?: string; fa: Cue[]; en: Cue[]; startAt: number; hasPrev: boolean; hasNext: boolean; autoplay: boolean; theater?: boolean; faTracks?: string[]; faTrack?: string
  bookmarks?: Bookmark[]; chapters?: Chapter[]; sprite?: SpriteInfo | null; offsets?: Record<string, number>; blurFa?: boolean; statuses?: Record<string, string>; title?: string }>()
const emit = defineEmits<{ ended: []; next: []; prev: []; position: [seconds: number]; theater: []; faTrack: [key: 'fa' | 'fa-yt']
  word: [pick: WordPick]; bookmark: [seconds: number]; offset: [track: string, value: number]; blurFa: [on: boolean] }>()

const root = ref<HTMLElement>()
const video = ref<HTMLVideoElement>()
const track = ref<HTMLElement>()
const time = ref(0)
const duration = ref(0)
const buffered = ref(0)
const paused = ref(true)
const started = ref(false)                                 // the first frame has played at least once
const volume = ref(1)
const muted = ref(false)
const rate = ref(1)
const menu = ref<'subs' | 'speed' | 'sleep' | 'more' | null>(null)

// Per-device player memory: volume, mute and speed survive reloads and the next video.
const MEM = 'oly.player'
const mem = (() => { try { return JSON.parse(localStorage.getItem(MEM) ?? '{}') as { volume?: number; muted?: boolean; rate?: number } } catch { return {} } })()
if (typeof mem.volume === 'number' && mem.volume >= 0 && mem.volume <= 1) volume.value = mem.volume
if (typeof mem.rate === 'number' && mem.rate >= 0.25 && mem.rate <= 3) rate.value = mem.rate
muted.value = mem.muted === true
watch([volume, muted, rate], () => { try { localStorage.setItem(MEM, JSON.stringify({ volume: volume.value, muted: muted.value, rate: rate.value })) } catch { /* private mode */ } })

const audioOnly = ref(localStorage.getItem('pardeh.audioOnly') === '1')   // listen with the picture hidden
watch(audioOnly, (v) => localStorage.setItem('pardeh.audioOnly', v ? '1' : '0'))
const sleep = ref<SleepTimer | null>(null)
const setSleep = (c: SleepChoice | null) => { sleep.value = c === null ? null : startSleep(c, performance.now()); menu.value = null }
const pageDir = computed(() => (locale.value === 'fa' ? 'rtl' : 'ltr'))
const sleepLabel = computed(() => { const m = sleepMinutesLeft(sleep.value, now.value); return sleep.value ? (m === null ? t('ln_sleepEnd') : `${m}m`) : '' })
let unbindSession: () => void = () => undefined
const loop = ref<Loop | null>(null)                       // sentence repeat (the current line)
const ab = ref<AbState>(AB_EMPTY)                         // A-B practice section
const activeLoop = (): Loop | null => abLoop(ab.value) ?? loop.value
const autoPause = ref(localStorage.getItem('pardeh.autopause') === '1')
watch(autoPause, (v) => localStorage.setItem('pardeh.autopause', v ? '1' : '0'))
const ambient = ref(localStorage.getItem('pardeh.ambient') !== '0')
watch(ambient, (v) => localStorage.setItem('pardeh.ambient', v ? '1' : '0'))
const glow = ref('rgba(240, 162, 74, 0.35)')
let pauseState: PauseState = { armed: null }
const help = ref(false)
const hover = ref<{ x: number; t: number } | null>(null)
const lastActivity = ref(performance.now())
const now = ref(performance.now())
let pointerKind: 'mouse' | 'touch' = 'mouse'
const prefs = ref<SubtitlePrefs>(clampPrefs((() => { try { return JSON.parse(localStorage.getItem('pardeh.subs') ?? '{}') } catch { return {} } })()))  // corrupt storage falls back to defaults
watch(prefs, (p) => localStorage.setItem('pardeh.subs', JSON.stringify(p)), { deep: true })
const mode = computed<SubMode>({ get: () => subMode(prefs.value), set: (m) => { Object.assign(prefs.value, modeFlags(m)) } })
const MODES: SubMode[] = ['dual', 'en', 'fa', 'off']
const modeLabel = (m: SubMode) => t('ds_mode' + m[0].toUpperCase() + m.slice(1))
const modeShort = computed(() => ({ dual: 'EN+FA', en: 'EN', fa: 'FA', off: '' })[mode.value])

// A short on-screen confirmation for keyboard and gesture actions ("+10 s", "1.5x"); replaced, never stacked.
const hud = ref<{ text: string; n: number } | null>(null)
let hudTimer = 0
function flash(text: string): void {
  hud.value = { text, n: (hud.value?.n ?? 0) + 1 }
  clearTimeout(hudTimer); hudTimer = window.setTimeout(() => { hud.value = null }, 900)
}

const visible = computed(() => controlsVisible({ paused: paused.value, menuOpen: menu.value !== null, lastActivity: lastActivity.value, now: now.value }))
const lines = computed(() => visibleLines(props.fa, props.en, time.value, prefs.value))
const cueList = computed(() => (props.en.length ? props.en : props.fa))
const chapterList = computed(() => (props.chapters ?? []).filter((c) => c.start > 0.5 && c.start < duration.value - 0.5))
const chapterAt = (s: number): string => { let name = ''; for (const c of props.chapters ?? []) if (c.start <= s + 0.01) name = c.title; return name }
const chapterNow = computed(() => chapterAt(time.value))
let raf = 0
let lastSaved = 0
const tick = () => {  // one rAF loop: smooth cue switching + idle detection
  if (video.value) {
    time.value = video.value.currentTime
    const b = video.value.buffered
    buffered.value = b.length ? b.end(b.length - 1) : 0
  }
  now.value = performance.now()
  learningTick()
  raf = requestAnimationFrame(tick)
}
const sampler = typeof document !== 'undefined' ? document.createElement('canvas') : null
let colour: [number, number, number] = [240, 162, 74]
let lastGlow = 0
const reducedMotion = () => !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
function learningTick(): void {
  const v = video.value
  if (!v || v.paused) return
  if (sleepElapsed(sleep.value, now.value)) { v.pause(); sleep.value = null; return }  // sleep timer
  const t = v.currentTime
  const to = loopSeek(activeLoop(), t)
  if (to !== null) { v.currentTime = to; return }
  const step = autoPauseStep(pauseState, currentCue(props.en, props.fa, t), t, autoPause.value)
  pauseState = step.state
  if (step.pause) v.pause()
  // Ambient glow: a throttled 8x8 sample of the frame; skipped when motion is reduced or the mode is off.
  if (props.theater && ambient.value && sampler && !reducedMotion() && now.value - lastGlow > 500) {
    lastGlow = now.value
    try {
      sampler.width = sampler.height = 8
      const g = sampler.getContext('2d', { willReadFrequently: true })
      g?.drawImage(v, 0, 0, 8, 8)
      if (g) { colour = easeColor(colour, averageColor(g.getImageData(0, 0, 8, 8).data)); glow.value = glowCss(colour) }
    } catch { /* tainted or unsupported canvas: keep the last colour */ }
  }
}
/** The English line on screen, for the speak button and the S shortcut. */
const englishLine = (): string | null => { const l = lines.value.find((x) => x.lang === 'en'); return l ? plain(l.text) : null }
const speakLine = (): void => { void speech.speak(englishLine(), 'player-line') }
let unregisterLine = (): void => undefined
function toggleLoop(): void {
  if (loop.value) { loop.value = null; return }
  const c = currentCue(props.en, props.fa, video.value?.currentTime ?? 0)
  if (c) loop.value = { start: c.start, end: c.end }
}
function pressAb(): void {
  ab.value = abPress(ab.value, video.value?.currentTime ?? 0)
  flash(ab.value.b !== null ? 'A–B' : ab.value.a !== null ? 'A' : '—')
}
const abLabel = computed(() => (ab.value.b !== null ? t('ds_abClear') : ab.value.a !== null ? t('ds_abSetB') : t('ds_abSetA')))
const primaryTrack = () => (prefs.value.showEn ? 'en' : props.faTrack ?? 'fa')
const offsetOf = (track: string) => props.offsets?.[track] ?? 0
const nudge = (track: string, d: 1 | -1) => emit('offset', track, stepOffset(offsetOf(track), d))
function pickWord(e: MouseEvent | KeyboardEvent, word: string, line: string): void {
  video.value?.pause()
  const fa = lines.value.find((l) => l.lang === 'fa')
  const cx = 'clientX' in e ? e.clientX : 0; const cy = 'clientY' in e ? e.clientY : 0  // a key press has no pointer position: the word's box is used
  const el = e.currentTarget as HTMLElement | null
  const r = el?.getBoundingClientRect()
  const block = el?.closest('.subs')?.getBoundingClientRect()  // horizontally on the word, vertically clear of the whole subtitle block so the sentence stays readable
  emit('word', {
    word, sentence: line, sentenceFa: fa ? plain(fa.text) : '', time: video.value?.currentTime ?? 0,
    x: r && r.width ? r.left + r.width / 2 : cx, y: block?.height ? block.top : r && r.width ? r.top : cy, y2: block?.height ? block.bottom : r && r.width ? r.bottom : cy,
  })
}
const poke = () => { lastActivity.value = performance.now() }
const onPointer = (e: PointerEvent) => { pointerKind = e.pointerType === 'mouse' ? 'mouse' : 'touch'; poke() }

function onLoaded(): void {
  const v = video.value!
  duration.value = v.duration
  v.volume = volume.value
  if (props.startAt > 1 && props.startAt < v.duration - 5) v.currentTime = props.startAt  // resume
  if (props.autoplay) void v.play().catch(() => undefined)
}
function onTime(): void {
  const v = video.value!
  if (Math.abs(v.currentTime - lastSaved) >= 5) { lastSaved = v.currentTime; emit('position', v.currentTime) }
}
const toggle = () => { const v = video.value!; if (v.paused) void v.play(); else v.pause() }
const seekTo = (s: number) => { video.value!.currentTime = clampTime(s, video.value!.duration || 0) }
const seekBy = (d: number) => { seekTo(video.value!.currentTime + d); flash((d > 0 ? '+' : '−') + Math.abs(d) + ' s') }
function jumpLine(dir: 1 | -1): void {
  const to = cueJump(cueList.value, video.value?.currentTime ?? 0, dir)
  if (to !== null) { seekTo(to); flash(t(dir > 0 ? 'ds_nextLine' : 'ds_prevLine')) }
}
const fullscreen = () => { if (document.fullscreenElement) void document.exitFullscreen(); else void root.value?.requestFullscreen() }
const pip = () => { const v = video.value!; if (document.pictureInPictureElement) void document.exitPictureInPicture(); else void v.requestPictureInPicture?.().catch(() => undefined) }
const setVolume = (x: number) => { const v = video.value!; volume.value = Math.min(1, Math.max(0, x)); v.volume = volume.value; if (volume.value > 0) muted.value = false }
const setRate = (r: number) => { rate.value = r; menu.value = null; flash(r + 'x') }
const RATES = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2]
const stepRate = (d: 1 | -1) => { const i = RATES.indexOf(rate.value); const n = RATES[Math.min(RATES.length - 1, Math.max(0, (i < 0 ? RATES.indexOf(1) : i) + d))]; rate.value = n; flash(n + 'x') }
const setMuted = (m: boolean) => { muted.value = m; flash(m ? t('ds_muted') : Math.round(volume.value * 100) + '%') }
const cycleMode = () => { mode.value = MODES[(MODES.indexOf(mode.value) + 1) % MODES.length]; flash(modeLabel(mode.value)) }

// Click on the picture: pause/play with a mouse; on touch the first tap only wakes the controls, a double tap on the sides seeks.
function onVideoClick(): void {
  if (menu.value) { menu.value = null; return }
  if (pointerKind === 'touch' && !visible.value) { poke(); return }
  toggle()
}
function onVideoDbl(e: MouseEvent): void {
  if (pointerKind !== 'touch') { fullscreen(); return }
  const r = root.value!.getBoundingClientRect(); const x = (e.clientX - r.left) / r.width
  if (x < 0.35) seekBy(-10); else if (x > 0.65) seekBy(10); else fullscreen()
}

// ---- scrubber ----------------------------------------------------------
const timeAt = (e: PointerEvent) => { const r = track.value!.getBoundingClientRect(); return hoverTime(e.clientX, r.left, r.width, duration.value) }
let dragging = false
const scrubbing = ref(false)
function onDown(e: PointerEvent): void { dragging = true; scrubbing.value = true; track.value!.setPointerCapture(e.pointerId); seekTo(timeAt(e)); onMove(e) }
function onMove(e: PointerEvent): void {
  const r = track.value!.getBoundingClientRect()
  const half = ((props.sprite?.tile_w ?? 0) / 2 || 38) + 6  // keep the tooltip inside the bar
  hover.value = { x: Math.min(Math.max(e.clientX - r.left, half), Math.max(half, r.width - half)), t: timeAt(e) }
  if (dragging) seekTo(hover.value.t)
}
const onUp = () => { dragging = false; scrubbing.value = false }
function onScrubKey(e: KeyboardEvent): void {  // the slider is also a keyboard target: arrows and Home/End
  const step = e.shiftKey ? 15 : 5
  if (e.key === 'ArrowLeft') seekBy(-step); else if (e.key === 'ArrowRight') seekBy(step)
  else if (e.key === 'Home') seekTo(0); else if (e.key === 'End') seekTo(duration.value)
  else return
  e.preventDefault(); e.stopPropagation()
}

function onKey(e: KeyboardEvent): void {
  if (modalOpen.value > 0) return  // the word card is open: its keys are its own
  const el = e.target as HTMLElement
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(el.tagName) && !(el as HTMLInputElement).type?.match(/range/)) return
  if (el.closest?.('[data-no-shortcuts]')) return
  if (e.ctrlKey || e.metaKey || e.altKey) return
  poke()
  const blur = blurKeyAction(e)
  if (blur) { e.preventDefault(); if (blur === 'toggle') emit('blurFa', !props.blurFa); else revealHeld.value = true; return }
  const k = e.key.toLowerCase()
  if (k === 's' && e.shiftKey) return  // Shift+S is pronounce (lib/speakTarget); plain S cycles the subtitle mode
  const map: Record<string, () => void> = {
    ' ': toggle, k: toggle, arrowright: () => seekBy(5), arrowleft: () => seekBy(-5), l: () => seekBy(10), j: () => seekBy(-10),
    arrowup: () => { setVolume(volume.value + 0.05); flash(Math.round(volume.value * 100) + '%') }, arrowdown: () => { setVolume(volume.value - 0.05); flash(Math.round(volume.value * 100) + '%') },
    f: fullscreen, t: () => emit('theater'), i: pip, m: () => setMuted(!muted.value),
    c: () => { prefs.value.showFa = !prefs.value.showFa }, e: () => { prefs.value.showEn = !prefs.value.showEn }, s: cycleMode,
    r: toggleLoop, v: pressAb, a: () => { autoPause.value = !autoPause.value }, b: () => emit('bookmark', video.value?.currentTime ?? 0),
    '[': () => nudge(primaryTrack(), -1), ']': () => nudge(primaryTrack(), 1),
    ',': () => jumpLine(-1), '.': () => jumpLine(1), '<': () => stepRate(-1), '>': () => stepRate(1),
    n: () => emit('next'), p: () => emit('prev'), '?': () => { help.value = !help.value }, escape: () => { help.value = false; menu.value = null },
  }
  const fn = map[k]
  if (fn) { e.preventDefault(); fn() }
}
const onKeyUp = (e: KeyboardEvent) => { if (e.key.toLowerCase() === 'h') revealHeld.value = false }
const onBlurWindow = () => { revealHeld.value = false }
function bindSession(): void {
  unbindSession()
  unbindSession = bindMediaSession({ title: props.title ?? '', artwork: props.poster }, {
    play: () => { void video.value?.play().catch(() => undefined) }, pause: () => video.value?.pause(), seekTo: (s) => seekTo(s), seekBy: (d) => seekBy(d),
    next: props.hasNext ? () => emit('next') : undefined, prev: props.hasPrev ? () => emit('prev') : undefined,
  })
}
watch(() => [props.title, props.poster, props.hasNext, props.hasPrev], bindSession)
watch(() => props.src, () => { ab.value = AB_EMPTY; loop.value = null; started.value = false })  // a loop never follows you to another video
const onEnded = () => { if (sleep.value?.choice === 'end') { sleep.value = null; return } emit('ended') }  // "end of video" stops autoplay too
onMounted(() => { unregisterLine = registerLineSource(englishLine); bindSession(); raf = requestAnimationFrame(tick); window.addEventListener('keydown', onKey); window.addEventListener('keyup', onKeyUp); window.addEventListener('blur', onBlurWindow) })
onBeforeUnmount(() => {
  unregisterLine()
  cancelAnimationFrame(raf); clearTimeout(hudTimer); unbindSession(); window.removeEventListener('keydown', onKey); window.removeEventListener('keyup', onKeyUp); window.removeEventListener('blur', onBlurWindow); revealHeld.value = false
  if (video.value) emit('position', video.value.currentTime)  // flush the position on leave
})
defineExpose({
  time,
  pause: () => video.value?.pause(),
  play: () => { void video.value?.play().catch(() => undefined) },
  seek: (s: number) => { if (video.value) seekTo(s) },
  snapshot: () => ({ time: video.value?.currentTime ?? 0, playing: !!video.value && !video.value.paused }),
})
/** Cheatsheet: grouped so it can be scanned, one row per action. */
const shortcutGroups: { title: string; rows: [string, string][] }[] = [
  { title: 'ds_gPlayback', rows: [['Space / K', 'playPause'], ['← →', 'seek5'], ['J / L', 'seek10'], ['↑ ↓', 'volume'], ['M', 'mute'], ['< >', 'speed'], ['N / P', 'nextPrev']] },
  { title: 'ds_gSubs', rows: [['S', 'subMode'], ['C', 'persian'], ['E', 'english'], ['H', 'revealFa'], ['Shift+H', 'blurFa'], ['[ ]', 'syncOffset'], ['Shift+S', 'speak']] },
  { title: 'ds_gPractice', rows: [[', .', 'lineJump'], ['R', 'loopLine'], ['V', 'abLoop'], ['A', 'autoPause'], ['B', 'bookmark']] },
  { title: 'ds_gView', rows: [['F', 'fullscreen'], ['T', 'theaterMode'], ['I', 'pip'], ['Ctrl+K', 'palette'], ['?', 'help']] },
]
</script>

<template>
  <div ref="root" class="player on-dark" :class="['look-' + prefs.look, { paused, idle: !visible, theater, started, scrubbing, 'audio-only': audioOnly }]" tabindex="0" data-testid="player"
    :style="{ '--glow': glow, '--sz': prefs.size / 100, '--bottom': prefs.bottom + '%' }" @pointermove="onPointer" @pointerdown="onPointer" @pointerleave="lastActivity = 0">
    <video ref="video" :src="src" :poster="poster" :muted="muted" :playbackRate.prop="rate" preload="metadata" playsinline
      @loadedmetadata="onLoaded" @timeupdate="onTime" @play="paused = false; started = true" @pause="paused = true" @ended="onEnded"
      @click="onVideoClick" @dblclick="onVideoDbl" @volumechange="volume = video!.volume" />
    <div v-if="audioOnly" class="audio-cover" data-testid="audio-cover" :style="poster ? { backgroundImage: `url(${poster})` } : {}"><Icon name="headphones" :size="48" /><span>{{ title }}</span></div>

    <div class="topbar" aria-hidden="true"><span class="topbar-title">{{ title }}</span></div>
    <button v-if="paused" class="big-play" :aria-label="t('play')" @click="toggle"><Icon name="play" :size="32" /></button>
    <Transition name="hud"><div v-if="hud" :key="hud.n" class="hud" role="status" aria-live="polite">{{ hud.text }}</div></Transition>

    <div class="subs" :class="{ lift: visible, reveal: revealHeld }" data-testid="subs">
      <div v-for="(l, i) in lines" :key="i + l.lang + l.text" class="line" :class="[l.lang, { blur: blurFa && l.lang === 'fa' }]" :dir="l.dir">
        <template v-if="l.lang === 'en'">
          <template v-for="(tok, j) in tokenize(l.text)" :key="j">
            <span v-if="tok.word" class="w" :class="'st-' + statusOf(statuses, tok.word)" role="button" tabindex="0" @click.stop="pickWord($event, tok.word, l.text)" @keydown.enter.stop.prevent="pickWord($event, tok.word, l.text)" @keydown.space.stop.prevent="pickWord($event, tok.word, l.text)">{{ tok.text }}</span>
            <template v-else>{{ tok.text }}</template>
          </template>
        </template>
        <template v-else>{{ l.text }}</template>
      </div>
    </div>

    <!-- Transport controls and the timeline keep the universal left-to-right order in RTL too; menus follow the page language. -->
    <div class="controls" dir="ltr" @click.stop>
      <div class="scrub-wrap">
        <div ref="track" class="scrub" role="slider" tabindex="0" :aria-label="t('ds_seekBack') + ' / ' + t('ds_seekFwd')" :aria-valuemin="0" :aria-valuemax="Math.round(duration)" :aria-valuenow="Math.round(time)"
          :aria-valuetext="formatTime(time) + (chapterNow ? ' · ' + chapterNow : '')" :style="{ '--p': percent(time, duration) }"
          @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp" @pointercancel="onUp" @pointerleave="hover = null" @keydown="onScrubKey">
          <i class="trk" />
          <i class="buf" :style="{ '--x': percent(buffered, duration) / 100 }" />
          <i v-if="ab.a !== null" class="ab" :style="{ left: percent(ab.a, duration) + '%', width: (ab.b !== null ? percent(ab.b - ab.a, duration) : 0) + '%' }" data-testid="ab-region" />
          <i class="played" :style="{ '--x': percent(time, duration) / 100 }" />
          <i v-for="c in chapterList" :key="c.start" class="chap" :style="{ left: percent(c.start, duration) + '%' }" data-testid="chapter-mark" />
          <i v-for="b in bookmarks ?? []" :key="b.id" class="mark" :style="{ left: percent(b.at_ms / 1000, duration) + '%' }" :title="b.note" data-testid="mark" />
          <i class="knob" />
          <span v-if="hover" class="tip" :style="{ transform: `translateX(${hover.x}px)` }">
            <span class="tip-in">
              <span v-if="sprite && tileStyle(sprite, hover.t)" class="tip-thumb" :style="tileStyle(sprite, hover.t)!" data-testid="preview" />
              <span v-if="chapterAt(hover.t)" class="tip-chap">{{ chapterAt(hover.t) }}</span>
              <span class="tip-time">{{ formatTime(hover.t) }}</span>
            </span>
          </span>
        </div>
      </div>
      <div class="bar">
        <div class="grp">
          <button class="ib hide-xs" :aria-label="t('ds_prevLine')" :data-tip="t('ds_prevLine') + ' ,'" @click="jumpLine(-1)"><Icon name="cue-prev" :size="20" /></button>
          <button class="ib main" :aria-label="paused ? t('play') : t('pause')" :data-tip="(paused ? t('play') : t('pause')) + ' K'" @click="toggle"><Icon :name="paused ? 'play' : 'pause'" :size="24" /></button>
          <button class="ib hide-xs" :aria-label="t('ds_nextLine')" :data-tip="t('ds_nextLine') + ' .'" @click="jumpLine(1)"><Icon name="cue-next" :size="20" /></button>
          <template v-if="hasPrev || hasNext">
            <button class="ib" :disabled="!hasPrev" :aria-label="t('prev')" :data-tip="t('prev') + ' P'" @click="emit('prev')"><Icon name="skip-prev" :size="19" /></button>
            <button class="ib" :disabled="!hasNext" :aria-label="t('next')" :data-tip="t('next') + ' N'" @click="emit('next')"><Icon name="skip-next" :size="19" /></button>
          </template>
        </div>
        <div class="grp vol-grp">
          <button class="ib hide-xs" :aria-label="t('sc_mute')" :aria-pressed="muted" data-tip="M" @click="setMuted(!muted)"><Icon :name="muted || volume === 0 ? 'mute' : 'volume'" :size="20" /></button>
          <input class="vol" type="range" min="0" max="1" step="0.05" :value="muted ? 0 : volume" aria-label="volume" :style="{ '--v': (muted ? 0 : volume) * 100 + '%' }" @input="setVolume(Number(($event.target as HTMLInputElement).value))" />
        </div>
        <span class="clock" aria-hidden="true">{{ formatTime(time) }} <i>/</i> {{ formatTime(duration) }}</span>
        <span v-if="chapterNow" class="chapter-now" :title="chapterNow">{{ chapterNow }}</span>
        <span class="grow" />
        <div class="grp">
          <div class="pop-wrap">
            <button class="ib txt" :class="{ on: mode !== 'off' }" :aria-expanded="menu === 'subs'" :aria-label="t('ds_subtitles')" :data-tip="t('ds_subtitles')" @click="menu = menu === 'subs' ? null : 'subs'">
              <Icon name="subtitles" :size="20" /><small v-if="modeShort">{{ modeShort }}</small>
            </button>
            <div v-if="menu === 'subs'" class="pop pop-subs" :dir="pageDir" data-testid="subs-menu">
              <div class="pop-row"><span class="pop-label">{{ t('ds_subtitles') }} <kbd>S</kbd></span></div>
              <div class="seg4" role="group" :aria-label="t('ds_subtitles')">
                <button v-for="m in MODES" :key="m" :aria-pressed="mode === m" :data-testid="'mode-' + m" @click="mode = m">{{ modeLabel(m) }}</button>
              </div>
              <div v-if="(faTracks?.length ?? 0) > 1" class="pop-row" data-testid="fa-tracks">
                <span>{{ t('persianTrack') }}</span>
                <select :value="faTrack" @change="emit('faTrack', ($event.target as HTMLSelectElement).value as 'fa' | 'fa-yt')">
                  <option v-for="k in faTracks" :key="k" :value="k">{{ k === 'fa' ? t('src_translated') : t('src_youtube-mt') }}</option>
                </select>
              </div>
              <label class="slider"><span>{{ t('size') }}</span><input v-model.number="prefs.size" type="range" min="60" max="220" :style="{ '--v': (prefs.size - 60) / 1.6 + '%' }" /></label>
              <label class="slider"><span>{{ t('position') }}</span><input v-model.number="prefs.bottom" type="range" min="0" max="60" :style="{ '--v': prefs.bottom / 0.6 + '%' }" /></label>
              <div class="pop-row"><span>{{ t('ds_look') }}</span></div>
              <div class="seg4" role="group" :aria-label="t('ds_look')">
                <button v-for="l in LOOKS" :key="l" :aria-pressed="prefs.look === l" :data-testid="'look-' + l" @click="prefs.look = l">{{ t('ds_look' + l[0].toUpperCase() + l.slice(1)) }}</button>
              </div>
              <button class="pop-item" @click="prefs.faFirst = !prefs.faFirst">{{ t('swapOrder') }}</button>
              <div class="pop-row" data-testid="offsets"><span>{{ t('ln_syncOffset') }} <kbd>[ ]</kbd></span></div>
              <div v-for="trk in ['en', faTrack ?? 'fa']" :key="trk" class="pop-row offset-row">
                <span>{{ trk === 'en' ? t('english') : t('persian') }}</span>
                <span class="stepper" dir="ltr">
                  <button :aria-label="trk + ' -0.1'" @click="nudge(trk, -1)">−</button>
                  <output>{{ formatOffset(offsetOf(trk)) }}</output>
                  <button :aria-label="trk + ' +0.1'" @click="nudge(trk, 1)">＋</button>
                </span>
              </div>
              <label class="switch"><input type="checkbox" :checked="blurFa" data-testid="blur-toggle" @change="emit('blurFa', ($event.target as HTMLInputElement).checked)" /> {{ t('ln_blurFa') }} <kbd>H</kbd></label>
              <label class="switch"><input v-model="autoPause" type="checkbox" /> {{ t('ln_autoPause') }} <kbd>A</kbd></label>
              <label class="switch"><input v-model="ambient" type="checkbox" /> {{ t('ln_ambient') }}</label>
            </div>
          </div>
          <div class="pop-wrap hide-xs">
            <button class="ib txt" :aria-expanded="menu === 'speed'" :aria-label="t('ds_speed')" :data-tip="t('ds_speed') + ' < >'" @click="menu = menu === 'speed' ? null : 'speed'"><span class="rate">{{ rate }}x</span></button>
            <div v-if="menu === 'speed'" class="pop pop-list speed" :dir="pageDir">
              <button v-for="r in RATES" :key="r" :class="{ on: r === rate }" :aria-pressed="r === rate" @click="setRate(r)">{{ r }}x</button>
            </div>
          </div>
          <button class="ib" :class="{ on: speech.speakingKey.value === 'player-line' }" :aria-label="t('tts_speak')" :data-tip="t('tts_speak') + ' Shift+S'" :disabled="!englishLine()" data-testid="speak-line" @click="speakLine"><Icon name="volume" :size="19" /></button>
          <button class="ib hide-md" :class="{ on: loop }" :aria-pressed="!!loop" :aria-label="t('ln_loopLine')" :data-tip="t('ln_loopLine') + ' R'" data-testid="loop-btn" @click="toggleLoop"><Icon name="repeat" :size="19" /></button>
          <button class="ib hide-md" :class="{ on: ab.a !== null }" :aria-pressed="ab.a !== null" :aria-label="t('ds_abLoop')" :data-tip="abLabel + ' V'" data-testid="ab-btn" @click="pressAb"><Icon name="ab-loop" :size="19" /></button>
          <button class="ib hide-md" :class="{ on: theater }" :aria-pressed="!!theater" :aria-label="t('theaterMode')" :data-tip="t('theaterMode') + ' T'" @click="emit('theater')"><Icon name="theater" :size="19" /></button>
          <button class="ib" :aria-label="t('fullscreen')" :data-tip="t('fullscreen') + ' F'" @click="fullscreen"><Icon name="fullscreen" :size="19" /></button>
          <div class="pop-wrap">
            <button class="ib" :class="{ on: audioOnly || !!sleep }" :aria-expanded="menu === 'more' || menu === 'sleep'" :aria-label="t('ds_more')" :data-tip="t('ds_more')" data-testid="more-btn" @click="menu = menu === 'more' ? null : 'more'"><Icon name="more" :size="20" /></button>
            <div v-if="menu === 'more'" class="pop pop-list" :dir="pageDir" data-testid="more-menu">
              <button class="pop-item show-xs" @click="jumpLine(-1); menu = null"><Icon name="cue-prev" :size="18" />{{ t('ds_prevLine') }}<kbd>,</kbd></button>
              <button class="pop-item show-xs" @click="jumpLine(1); menu = null"><Icon name="cue-next" :size="18" />{{ t('ds_nextLine') }}<kbd>.</kbd></button>
              <button class="pop-item show-xs" @click="stepRate(1); menu = null"><span class="rate-ico">{{ rate }}x</span>{{ t('ds_speed') }}<kbd>&gt;</kbd></button>
              <button class="pop-item show-md" :class="{ on: !!loop }" @click="toggleLoop(); menu = null"><Icon name="repeat" :size="18" />{{ t('ln_loopLine') }}<kbd>R</kbd></button>
              <button class="pop-item show-md" :class="{ on: ab.a !== null }" @click="pressAb(); menu = null"><Icon name="ab-loop" :size="18" />{{ abLabel }}<kbd>V</kbd></button>
              <button class="pop-item" :class="{ on: audioOnly }" :aria-pressed="audioOnly" data-testid="audio-btn" @click="audioOnly = !audioOnly"><Icon name="headphones" :size="18" />{{ t('ln_audioOnly') }}</button>
              <button class="pop-item" :class="{ on: !!sleep }" data-testid="sleep-btn" @click="menu = 'sleep'"><Icon name="clock" :size="18" />{{ t('ln_sleepTimer') }}<small v-if="sleep" class="sleep-left">{{ sleepLabel }}</small></button>
              <button class="pop-item" @click="emit('bookmark', video?.currentTime ?? 0); menu = null"><Icon name="bookmark" :size="18" />{{ t('ln_addBookmark') }}<kbd>B</kbd></button>
              <button class="pop-item" @click="pip(); menu = null"><Icon name="pip" :size="18" />{{ t('pipTitle') }}<kbd>I</kbd></button>
              <button class="pop-item show-md" @click="emit('theater'); menu = null"><Icon name="theater" :size="18" />{{ t('theaterMode') }}<kbd>T</kbd></button>
              <button class="pop-item" @click="help = true; menu = null"><Icon name="help" :size="18" />{{ t('ds_shortcuts') }}<kbd>?</kbd></button>
            </div>
            <div v-if="menu === 'sleep'" class="pop pop-list speed" :dir="pageDir" data-testid="sleep-menu">
              <button v-for="c in SLEEP_CHOICES" :key="c" :class="{ on: sleep?.choice === c }" @click="setSleep(c)">{{ c === 'end' ? t('ln_sleepEnd') : c + 'm' }}</button>
              <button v-if="sleep" @click="setSleep(null)">{{ t('ln_sleepOff') }}</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div v-if="help" class="help" role="dialog" aria-modal="true" :aria-label="t('ds_shortcuts')" data-testid="help" @click="help = false">
      <div class="help-card" :dir="pageDir" @click.stop>
        <header><h2>{{ t('ds_shortcuts') }}</h2><button class="ib" :aria-label="t('ds_close')" @click="help = false"><Icon name="close" :size="18" /></button></header>
        <div class="help-grid">
          <section v-for="g in shortcutGroups" :key="g.title">
            <h3>{{ t(g.title) }}</h3>
            <dl><template v-for="[k, label] in g.rows" :key="k"><dt><kbd dir="ltr">{{ k }}</kbd></dt><dd>{{ t('sc_' + label) }}</dd></template></dl>
          </section>
        </div>
      </div>
    </div>
  </div>
</template>
