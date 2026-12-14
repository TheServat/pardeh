<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { locale, t } from '../i18n'
import { formatTime, type Cue } from '../lib/cues'
import { clampTime, controlsVisible, hoverTime, percent } from '../lib/playerLogic'
import { clampPrefs, visibleLines, type SubtitlePrefs } from '../lib/subtitleView'
import { averageColor, easeColor, glowCss } from '../lib/ambient'
import { autoPauseStep, currentCue, loopSeek, type Loop, type PauseState } from '../lib/loop'
import { formatOffset, stepOffset } from '../lib/offset'
import { blurKeyAction, revealHeld } from '../lib/blur'
import { bindMediaSession } from '../lib/mediaSession'
import { SLEEP_CHOICES, sleepElapsed, sleepMinutesLeft, startSleep, type SleepChoice, type SleepTimer } from '../lib/sleep'
import { tileStyle } from '../lib/sprite'
import Icon from './Icon.vue'
import { statusOf } from '../lib/wordStatus'
import { plain, tokenize } from '../lib/words'
import type { Bookmark, SpriteInfo, WordPick } from '../learningTypes'

const props = defineProps<{ src: string; poster?: string; fa: Cue[]; en: Cue[]; startAt: number; hasPrev: boolean; hasNext: boolean; autoplay: boolean; theater?: boolean; faTracks?: string[]; faTrack?: string
  bookmarks?: Bookmark[]; sprite?: SpriteInfo | null; offsets?: Record<string, number>; blurFa?: boolean; statuses?: Record<string, string>; title?: string }>()
const emit = defineEmits<{ ended: []; next: []; prev: []; position: [seconds: number]; theater: []; faTrack: [key: 'fa' | 'fa-yt']
  word: [pick: WordPick]; bookmark: [seconds: number]; offset: [track: string, value: number]; blurFa: [on: boolean] }>()

const root = ref<HTMLElement>()
const video = ref<HTMLVideoElement>()
const track = ref<HTMLElement>()
const time = ref(0)
const duration = ref(0)
const buffered = ref(0)
const paused = ref(true)
const volume = ref(1)
const muted = ref(false)
const rate = ref(1)
const menu = ref<'subs' | 'speed' | 'sleep' | null>(null)
const audioOnly = ref(localStorage.getItem('pardeh.audioOnly') === '1')   // listen with the picture hidden
watch(audioOnly, (v) => localStorage.setItem('pardeh.audioOnly', v ? '1' : '0'))
const sleep = ref<SleepTimer | null>(null)
const setSleep = (c: SleepChoice | null) => { sleep.value = c === null ? null : startSleep(c, performance.now()); menu.value = null }
const pageDir = computed(() => (locale.value === 'fa' ? 'rtl' : 'ltr'))
const sleepLabel = computed(() => { const m = sleepMinutesLeft(sleep.value, now.value); return sleep.value ? (m === null ? t('ln_sleepEnd') : `${m}m`) : '' })
let unbindSession: () => void = () => undefined
const loop = ref<Loop | null>(null)                       // sentence repeat (A-B on the current cue)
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
const prefs = ref<SubtitlePrefs>(clampPrefs(JSON.parse(localStorage.getItem('pardeh.subs') ?? '{}')))
watch(prefs, (p) => localStorage.setItem('pardeh.subs', JSON.stringify(p)), { deep: true })

const visible = computed(() => controlsVisible({ paused: paused.value, menuOpen: menu.value !== null, lastActivity: lastActivity.value, now: now.value }))
const lines = computed(() => visibleLines(props.fa, props.en, time.value, prefs.value))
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
  const to = loopSeek(loop.value, t)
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
function toggleLoop(): void {
  if (loop.value) { loop.value = null; return }
  const c = currentCue(props.en, props.fa, video.value?.currentTime ?? 0)
  if (c) loop.value = { start: c.start, end: c.end }
}
const primaryTrack = () => (prefs.value.showEn ? 'en' : props.faTrack ?? 'fa')
const offsetOf = (track: string) => props.offsets?.[track] ?? 0
const nudge = (track: string, d: 1 | -1) => emit('offset', track, stepOffset(offsetOf(track), d))
function pickWord(e: MouseEvent, word: string, line: string): void {
  video.value?.pause()
  const fa = lines.value.find((l) => l.lang === 'fa')
  emit('word', { word, sentence: line, sentenceFa: fa ? plain(fa.text) : '', time: video.value?.currentTime ?? 0, x: e.clientX, y: e.clientY })
}
const poke = () => { lastActivity.value = performance.now() }

function onLoaded(): void {
  const v = video.value!
  duration.value = v.duration
  if (props.startAt > 1 && props.startAt < v.duration - 5) v.currentTime = props.startAt  // resume
  if (props.autoplay) void v.play().catch(() => undefined)
}
function onTime(): void {
  const v = video.value!
  if (Math.abs(v.currentTime - lastSaved) >= 5) { lastSaved = v.currentTime; emit('position', v.currentTime) }
}
const toggle = () => { const v = video.value!; if (v.paused) void v.play(); else v.pause() }
const seekTo = (s: number) => { video.value!.currentTime = clampTime(s, video.value!.duration || 0) }
const seekBy = (d: number) => seekTo(video.value!.currentTime + d)
const fullscreen = () => { if (document.fullscreenElement) void document.exitFullscreen(); else void root.value?.requestFullscreen() }
const pip = () => { const v = video.value!; if (document.pictureInPictureElement) void document.exitPictureInPicture(); else void v.requestPictureInPicture?.().catch(() => undefined) }
const setVolume = (x: number) => { const v = video.value!; volume.value = Math.min(1, Math.max(0, x)); v.volume = volume.value; if (volume.value > 0) muted.value = false }
const setRate = (r: number) => { rate.value = r; menu.value = null }

// ---- scrubber ----------------------------------------------------------
const timeAt = (e: PointerEvent) => { const r = track.value!.getBoundingClientRect(); return hoverTime(e.clientX, r.left, r.width, duration.value) }
let dragging = false
function onDown(e: PointerEvent): void { dragging = true; track.value!.setPointerCapture(e.pointerId); seekTo(timeAt(e)) }
function onMove(e: PointerEvent): void {
  const r = track.value!.getBoundingClientRect()
  hover.value = { x: Math.min(Math.max(e.clientX - r.left, 0), r.width), t: timeAt(e) }
  if (dragging) seekTo(hover.value.t)
}
const onUp = () => { dragging = false }

function onKey(e: KeyboardEvent): void {
  const el = e.target as HTMLElement
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(el.tagName) && !(el as HTMLInputElement).type?.match(/range/)) return
  if (el.closest?.('[data-no-shortcuts]')) return
  if (e.ctrlKey || e.metaKey || e.altKey) return
  poke()
  const blur = blurKeyAction(e)
  if (blur) { e.preventDefault(); if (blur === 'toggle') emit('blurFa', !props.blurFa); else revealHeld.value = true; return }
  const k = e.key.toLowerCase()
  const map: Record<string, () => void> = {
    ' ': toggle, k: toggle, arrowright: () => seekBy(5), arrowleft: () => seekBy(-5), l: () => seekBy(10), j: () => seekBy(-10),
    arrowup: () => setVolume(volume.value + 0.05), arrowdown: () => setVolume(volume.value - 0.05),
    f: fullscreen, t: () => emit('theater'), i: pip, m: () => { muted.value = !muted.value },
    c: () => { prefs.value.showFa = !prefs.value.showFa }, e: () => { prefs.value.showEn = !prefs.value.showEn },
    r: toggleLoop, a: () => { autoPause.value = !autoPause.value }, b: () => emit('bookmark', video.value?.currentTime ?? 0),
    '[': () => nudge(primaryTrack(), -1), ']': () => nudge(primaryTrack(), 1),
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
const onEnded = () => { if (sleep.value?.choice === 'end') { sleep.value = null; return } emit('ended') }  // "end of video" stops autoplay too
onMounted(() => { bindSession(); raf = requestAnimationFrame(tick); window.addEventListener('keydown', onKey); window.addEventListener('keyup', onKeyUp); window.addEventListener('blur', onBlurWindow) })
onBeforeUnmount(() => {
  cancelAnimationFrame(raf); unbindSession(); window.removeEventListener('keydown', onKey); window.removeEventListener('keyup', onKeyUp); window.removeEventListener('blur', onBlurWindow); revealHeld.value = false
  if (video.value) emit('position', video.value.currentTime)  // flush the position on leave
})
defineExpose({
  time,
  pause: () => video.value?.pause(),
  play: () => { void video.value?.play().catch(() => undefined) },
  seek: (s: number) => { if (video.value) seekTo(s) },
  snapshot: () => ({ time: video.value?.currentTime ?? 0, playing: !!video.value && !video.value.paused }),
})
const shortcuts = [['Space / K', 'playPause'], ['← →', 'seek5'], ['J / L', 'seek10'], ['↑ ↓', 'volume'], ['F', 'fullscreen'], ['T', 'theaterMode'],
  ['I', 'pip'], ['M', 'mute'], ['C', 'persian'], ['E', 'english'], ['N / P', 'nextPrev'], ['H', 'revealFa'], ['Shift+H', 'blurFa'], ['R', 'loopLine'], ['A', 'autoPause'], ['B', 'bookmark'], ['[ ]', 'syncOffset'], ['Ctrl+K', 'palette'], ['?', 'help']] as const
</script>

<template>
  <div ref="root" class="player" :class="{ paused, idle: !visible, theater, 'audio-only': audioOnly }" tabindex="0" data-testid="player"
    @pointermove="poke" @pointerdown="poke" @pointerleave="lastActivity = 0" :style="{ '--glow': glow }">
    <video ref="video" :src="src" :poster="poster" :muted="muted" :playbackRate.prop="rate" preload="metadata" playsinline
      @loadedmetadata="onLoaded" @timeupdate="onTime" @play="paused = false" @pause="paused = true" @ended="onEnded"
      @click="menu ? (menu = null) : toggle()" @dblclick="fullscreen" @volumechange="volume = video!.volume" />
    <div v-if="audioOnly" class="audio-cover" data-testid="audio-cover" :style="poster ? { backgroundImage: `url(${poster})` } : {}"><Icon name="headphones" :size="48" /><span>{{ title }}</span></div>
    <button v-if="paused" class="big-play" :aria-label="t('play')" @click="toggle"><Icon name="play" :size="34" /></button>
    <div class="subs" :class="{ lift: visible, reveal: revealHeld }" :style="{ bottom: prefs.bottom + '%', fontSize: 1.5 * prefs.size / 100 + 'rem' }" data-testid="subs">
      <div v-for="(l, i) in lines" :key="i + l.lang + l.text" class="line" :class="[l.lang, { blur: blurFa && l.lang === 'fa' }]" :dir="l.dir">
        <template v-if="l.lang === 'en'">
          <template v-for="(tok, j) in tokenize(l.text)" :key="j">
            <span v-if="tok.word" class="w" :class="'st-' + statusOf(statuses, tok.word)" role="button" @click.stop="pickWord($event, tok.word, l.text)">{{ tok.text }}</span>
            <template v-else>{{ tok.text }}</template>
          </template>
        </template>
        <template v-else>{{ l.text }}</template>
      </div>
    </div>

    <!-- Transport controls and the timeline keep the universal left-to-right order in RTL too; menus follow the page language. -->
    <div class="controls" dir="ltr" @click.stop>
      <div ref="track" class="scrub" role="slider" aria-label="seek" :aria-valuemin="0" :aria-valuemax="Math.round(duration)" :aria-valuenow="Math.round(time)"
        @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp" @pointercancel="onUp" @pointerleave="hover = null">
        <i class="buf" :style="{ width: percent(buffered, duration) + '%' }" />
        <i class="played" :style="{ width: percent(time, duration) + '%' }" />
        <i class="knob" :style="{ left: percent(time, duration) + '%' }" />
        <i v-for="b in bookmarks ?? []" :key="b.id" class="mark" :style="{ left: percent(b.at_ms / 1000, duration) + '%' }" :title="b.note" data-testid="mark" />
        <span v-if="hover" class="tip" :style="{ left: hover.x + 'px' }">
          <span v-if="sprite && tileStyle(sprite, hover.t)" class="tip-thumb" :style="tileStyle(sprite, hover.t)!" data-testid="preview" />
          {{ formatTime(hover.t) }}
        </span>
      </div>
      <div class="bar">
        <button :disabled="!hasPrev" :title="t('prev') + ' (P)'" @click="emit('prev')"><Icon name="skip-prev" :size="20" /></button>
        <button class="main" :title="paused ? t('play') : t('pause')" @click="toggle"><Icon :name="paused ? 'play' : 'pause'" :size="22" /></button>
        <button :disabled="!hasNext" :title="t('next') + ' (N)'" @click="emit('next')"><Icon name="skip-next" :size="20" /></button>
        <button :title="'M'" @click="muted = !muted"><Icon :name="muted || volume === 0 ? 'mute' : 'volume'" :size="20" /></button>
        <input class="vol" type="range" min="0" max="1" step="0.05" :value="muted ? 0 : volume" aria-label="volume" @input="setVolume(Number(($event.target as HTMLInputElement).value))" />
        <span class="clock">{{ formatTime(time) }} / {{ formatTime(duration) }}</span>
        <span class="grow" />
        <div class="pop-wrap">
          <button :class="{ on: prefs.showFa || prefs.showEn }" :aria-expanded="menu === 'subs'" @click="menu = menu === 'subs' ? null : 'subs'"><Icon name="subtitles" :size="20" /></button>
          <div v-if="menu === 'subs'" class="pop" :dir="pageDir" data-testid="subs-menu">
            <label class="switch"><input v-model="prefs.showFa" type="checkbox" /> {{ t('persian') }} <kbd>C</kbd></label>
            <label class="switch"><input v-model="prefs.showEn" type="checkbox" /> {{ t('english') }} <kbd>E</kbd></label>
            <div v-if="(faTracks?.length ?? 0) > 1" class="switch" data-testid="fa-tracks">
              <span>{{ t('persianTrack') }}</span>
              <select :value="faTrack" @change="emit('faTrack', ($event.target as HTMLSelectElement).value as 'fa' | 'fa-yt')">
                <option v-for="k in faTracks" :key="k" :value="k">{{ k === 'fa' ? t('src_translated') : t('src_youtube-mt') }}</option>
              </select>
            </div>
            <label class="slider">{{ t('size') }}<input v-model.number="prefs.size" type="range" min="60" max="220" /></label>
            <label class="slider">{{ t('position') }}<input v-model.number="prefs.bottom" type="range" min="0" max="60" /></label>
            <button @click="prefs.faFirst = !prefs.faFirst">{{ t('swapOrder') }}</button>
            <div class="switch" data-testid="offsets">
              <span>{{ t('ln_syncOffset') }} <kbd>[ ]</kbd></span>
            </div>
            <div v-for="trk in ['en', faTrack ?? 'fa']" :key="trk" class="switch offset-row">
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
        <button :class="{ on: audioOnly }" :aria-pressed="audioOnly" :title="t('ln_audioOnly')" data-testid="audio-btn" @click="audioOnly = !audioOnly"><Icon name="headphones" :size="19" /></button>
        <div class="pop-wrap">
          <button :class="{ on: !!sleep }" :aria-expanded="menu === 'sleep'" :title="t('ln_sleepTimer')" data-testid="sleep-btn" @click="menu = menu === 'sleep' ? null : 'sleep'"><Icon name="clock" :size="19" /><small v-if="sleep" class="sleep-left">{{ sleepLabel }}</small></button>
          <div v-if="menu === 'sleep'" class="pop speed" :dir="pageDir" data-testid="sleep-menu">
            <button v-for="c in SLEEP_CHOICES" :key="c" :class="{ on: sleep?.choice === c }" @click="setSleep(c)">{{ c === 'end' ? t('ln_sleepEnd') : c + 'm' }}</button>
            <button v-if="sleep" @click="setSleep(null)">{{ t('ln_sleepOff') }}</button>
          </div>
        </div>
        <div class="pop-wrap">
          <button :aria-expanded="menu === 'speed'" @click="menu = menu === 'speed' ? null : 'speed'">{{ rate }}x</button>
          <div v-if="menu === 'speed'" class="pop speed" :dir="pageDir">
            <button v-for="r in [0.5, 0.75, 1, 1.25, 1.5, 2]" :key="r" :class="{ on: r === rate }" @click="setRate(r)">{{ r }}x</button>
          </div>
        </div>
        <button :class="{ on: loop }" :title="t('ln_loopLine') + ' (R)'" data-testid="loop-btn" @click="toggleLoop"><Icon name="repeat" :size="19" /></button>
        <button :title="t('ln_addBookmark') + ' (B)'" @click="emit('bookmark', video?.currentTime ?? 0)"><Icon name="bookmark" :size="19" /></button>
        <button :title="t('pipTitle') + ' (I)'" @click="pip"><Icon name="pip" :size="19" /></button>
        <button :class="{ on: theater }" :title="t('theaterMode') + ' (T)'" @click="emit('theater')"><Icon name="theater" :size="19" /></button>
        <button :title="t('fullscreen') + ' (F)'" @click="fullscreen"><Icon name="fullscreen" :size="19" /></button>
        <button :title="t('help') + ' (?)'" @click="help = !help"><Icon name="help" :size="19" /></button>
      </div>
    </div>

    <div v-if="help" class="help" data-testid="help" @click="help = false">
      <dl><template v-for="[k, label] in shortcuts" :key="k"><dt><kbd>{{ k }}</kbd></dt><dd>{{ t('sc_' + label) }}</dd></template></dl>
    </div>
  </div>
</template>
