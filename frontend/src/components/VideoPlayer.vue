<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { t } from '../i18n'
import { formatTime, type Cue } from '../lib/cues'
import { clampTime, controlsVisible, hoverTime, percent } from '../lib/playerLogic'
import { clampPrefs, visibleLines, type SubtitlePrefs } from '../lib/subtitleView'

const props = defineProps<{ src: string; poster?: string; fa: Cue[]; en: Cue[]; startAt: number; hasPrev: boolean; hasNext: boolean; autoplay: boolean; theater?: boolean; faTracks?: string[]; faTrack?: string }>()
const emit = defineEmits<{ ended: []; next: []; prev: []; position: [seconds: number]; theater: []; faTrack: [key: 'fa' | 'fa-yt'] }>()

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
const menu = ref<'subs' | 'speed' | null>(null)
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
  raf = requestAnimationFrame(tick)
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
  if (e.ctrlKey || e.metaKey || e.altKey) return
  poke()
  const k = e.key.toLowerCase()
  const map: Record<string, () => void> = {
    ' ': toggle, k: toggle, arrowright: () => seekBy(5), arrowleft: () => seekBy(-5), l: () => seekBy(10), j: () => seekBy(-10),
    arrowup: () => setVolume(volume.value + 0.05), arrowdown: () => setVolume(volume.value - 0.05),
    f: fullscreen, t: () => emit('theater'), i: pip, m: () => { muted.value = !muted.value },
    c: () => { prefs.value.showFa = !prefs.value.showFa }, e: () => { prefs.value.showEn = !prefs.value.showEn },
    n: () => emit('next'), p: () => emit('prev'), '?': () => { help.value = !help.value }, escape: () => { help.value = false; menu.value = null },
  }
  const fn = map[k]
  if (fn) { e.preventDefault(); fn() }
}
onMounted(() => { raf = requestAnimationFrame(tick); window.addEventListener('keydown', onKey) })
onBeforeUnmount(() => {
  cancelAnimationFrame(raf); window.removeEventListener('keydown', onKey)
  if (video.value) emit('position', video.value.currentTime)  // flush the position on leave
})
defineExpose({ time })
const shortcuts = [['Space / K', 'playPause'], ['← →', 'seek5'], ['J / L', 'seek10'], ['↑ ↓', 'volume'], ['F', 'fullscreen'], ['T', 'theaterMode'],
  ['I', 'pip'], ['M', 'mute'], ['C', 'persian'], ['E', 'english'], ['N / P', 'nextPrev'], ['?', 'help']] as const
</script>

<template>
  <div ref="root" class="player" :class="{ paused, idle: !visible, theater }" tabindex="0" data-testid="player"
    @pointermove="poke" @pointerdown="poke" @pointerleave="lastActivity = 0">
    <video ref="video" :src="src" :poster="poster" :muted="muted" :playbackRate.prop="rate" preload="metadata" playsinline
      @loadedmetadata="onLoaded" @timeupdate="onTime" @play="paused = false" @pause="paused = true" @ended="emit('ended')"
      @click="menu ? (menu = null) : toggle()" @dblclick="fullscreen" @volumechange="volume = video!.volume" />
    <button v-if="paused" class="big-play" :aria-label="t('play')" @click="toggle">▶</button>
    <div class="subs" :class="{ lift: visible }" :style="{ bottom: prefs.bottom + '%', fontSize: 1.5 * prefs.size / 100 + 'rem' }" data-testid="subs">
      <div v-for="(l, i) in lines" :key="i + l.lang + l.text" class="line" :class="l.lang" :dir="l.dir">{{ l.text }}</div>
    </div>

    <div class="controls" @click.stop>
      <div ref="track" class="scrub" role="slider" aria-label="seek" :aria-valuemin="0" :aria-valuemax="Math.round(duration)" :aria-valuenow="Math.round(time)"
        @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp" @pointercancel="onUp" @pointerleave="hover = null">
        <i class="buf" :style="{ width: percent(buffered, duration) + '%' }" />
        <i class="played" :style="{ width: percent(time, duration) + '%' }" />
        <i class="knob" :style="{ left: percent(time, duration) + '%' }" />
        <span v-if="hover" class="tip" :style="{ left: hover.x + 'px' }">{{ formatTime(hover.t) }}</span>
      </div>
      <div class="bar">
        <button :disabled="!hasPrev" :title="t('prev') + ' (P)'" @click="emit('prev')">⏮</button>
        <button class="main" :title="paused ? t('play') : t('pause')" @click="toggle">{{ paused ? '▶' : '⏸' }}</button>
        <button :disabled="!hasNext" :title="t('next') + ' (N)'" @click="emit('next')">⏭</button>
        <button :title="'M'" @click="muted = !muted">{{ muted || volume === 0 ? '🔇' : '🔊' }}</button>
        <input class="vol" type="range" min="0" max="1" step="0.05" :value="muted ? 0 : volume" aria-label="volume" @input="setVolume(Number(($event.target as HTMLInputElement).value))" />
        <span class="clock">{{ formatTime(time) }} / {{ formatTime(duration) }}</span>
        <span class="grow" />
        <div class="pop-wrap">
          <button :class="{ on: prefs.showFa || prefs.showEn }" :aria-expanded="menu === 'subs'" @click="menu = menu === 'subs' ? null : 'subs'">CC</button>
          <div v-if="menu === 'subs'" class="pop" data-testid="subs-menu">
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
          </div>
        </div>
        <div class="pop-wrap">
          <button :aria-expanded="menu === 'speed'" @click="menu = menu === 'speed' ? null : 'speed'">{{ rate }}x</button>
          <div v-if="menu === 'speed'" class="pop speed">
            <button v-for="r in [0.5, 0.75, 1, 1.25, 1.5, 2]" :key="r" :class="{ on: r === rate }" @click="setRate(r)">{{ r }}x</button>
          </div>
        </div>
        <button :title="t('pipTitle') + ' (I)'" @click="pip">⧉</button>
        <button :class="{ on: theater }" :title="t('theaterMode') + ' (T)'" @click="emit('theater')">▭</button>
        <button :title="t('fullscreen') + ' (F)'" @click="fullscreen">⛶</button>
        <button :title="t('help') + ' (?)'" @click="help = !help">?</button>
      </div>
    </div>

    <div v-if="help" class="help" data-testid="help" @click="help = false">
      <dl><template v-for="[k, label] in shortcuts" :key="k"><dt><kbd>{{ k }}</kbd></dt><dd>{{ t('sc_' + label) }}</dd></template></dl>
    </div>
  </div>
</template>
