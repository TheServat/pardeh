<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { t } from '../i18n'
import { formatTime, type Cue } from '../lib/cues'
import { clampPrefs, visibleLines, type SubtitlePrefs } from '../lib/subtitleView'

const props = defineProps<{ src: string; poster?: string; fa: Cue[]; en: Cue[]; startAt: number; hasPrev: boolean; hasNext: boolean; autoplay: boolean }>()
const emit = defineEmits<{ ended: []; next: []; prev: []; position: [seconds: number] }>()

const root = ref<HTMLElement>()
const video = ref<HTMLVideoElement>()
const time = ref(0)
const duration = ref(0)
const paused = ref(true)
const volume = ref(1)
const muted = ref(false)
const rate = ref(1)
const showPrefs = ref(false)
const prefs = ref<SubtitlePrefs>(clampPrefs(JSON.parse(localStorage.getItem('pardeh.subs') ?? '{}')))
watch(prefs, (p) => localStorage.setItem('pardeh.subs', JSON.stringify(p)), { deep: true })

const lines = computed(() => visibleLines(props.fa, props.en, time.value, prefs.value))
let raf = 0
const tick = () => { if (video.value) time.value = video.value.currentTime; raf = requestAnimationFrame(tick) }  // smooth cue switching
let lastSaved = 0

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
const seekBy = (d: number) => { const v = video.value!; v.currentTime = Math.min(Math.max(v.currentTime + d, 0), v.duration || 0) }
const fullscreen = () => { if (document.fullscreenElement) void document.exitFullscreen(); else void root.value?.requestFullscreen() }
const setVolume = (x: number) => { const v = video.value!; volume.value = Math.min(1, Math.max(0, x)); v.volume = volume.value }

function onKey(e: KeyboardEvent): void {
  const el = e.target as HTMLElement
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(el.tagName) && !(el as HTMLInputElement).type?.match(/range/)) return
  if (e.ctrlKey || e.metaKey || e.altKey) return
  const k = e.key.toLowerCase()
  const handled = ({
    ' ': toggle, k: toggle, arrowright: () => seekBy(5), arrowleft: () => seekBy(-5), l: () => seekBy(10), j: () => seekBy(-10),
    arrowup: () => setVolume(volume.value + 0.05), arrowdown: () => setVolume(volume.value - 0.05),
    f: fullscreen, m: () => { muted.value = !muted.value }, c: () => { prefs.value.showFa = !prefs.value.showFa },
    e: () => { prefs.value.showEn = !prefs.value.showEn }, n: () => emit('next'), p: () => emit('prev'),
  } as Record<string, () => void>)[k]
  if (handled) { e.preventDefault(); handled() }
}
onMounted(() => { raf = requestAnimationFrame(tick); window.addEventListener('keydown', onKey) })
onBeforeUnmount(() => {
  cancelAnimationFrame(raf); window.removeEventListener('keydown', onKey)
  if (video.value) emit('position', video.value.currentTime)  // flush the position on leave
})
defineExpose({ time })
</script>

<template>
  <div ref="root" class="player" :class="{ paused }" tabindex="0" data-testid="player">
    <video ref="video" :src="src" :poster="poster" :muted="muted" :playbackRate.prop="rate" preload="metadata" playsinline
      @loadedmetadata="onLoaded" @timeupdate="onTime" @play="paused = false" @pause="paused = true" @ended="emit('ended')" @click="toggle"
      @dblclick="fullscreen" @volumechange="volume = video!.volume" />
    <div class="subs" :style="{ bottom: prefs.bottom + '%', fontSize: 1.35 * prefs.size / 100 + 'rem' }" data-testid="subs">
      <div v-for="(l, i) in lines" :key="i + l.lang + l.text" class="line" :class="l.lang" :dir="l.dir">{{ l.text }}</div>
    </div>
    <div class="controls" @click.stop>
      <input class="seek" type="range" min="0" :max="duration || 0" step="0.1" :value="time" aria-label="seek"
        @input="video!.currentTime = Number(($event.target as HTMLInputElement).value)" />
      <div class="btns">
        <button :disabled="!hasPrev" :title="t('prev')" @click="emit('prev')">⏮</button>
        <button :title="paused ? 'Play' : 'Pause'" @click="toggle">{{ paused ? '▶' : '⏸' }}</button>
        <button :disabled="!hasNext" :title="t('next')" @click="emit('next')">⏭</button>
        <span style="font-size:.85rem">{{ formatTime(time) }} / {{ formatTime(duration) }}</span>
        <span class="grow" />
        <button :style="{ opacity: prefs.showFa ? 1 : .4 }" title="C" @click="prefs.showFa = !prefs.showFa">فا</button>
        <button :style="{ opacity: prefs.showEn ? 1 : .4 }" title="E" @click="prefs.showEn = !prefs.showEn">EN</button>
        <button @click="showPrefs = !showPrefs">Aa</button>
        <button @click="muted = !muted">{{ muted ? '🔇' : '🔊' }}</button>
        <input type="range" min="0" max="1" step="0.05" :value="volume" style="width:70px" aria-label="volume" @input="setVolume(Number(($event.target as HTMLInputElement).value))" />
        <select v-model.number="rate" aria-label="speed"><option v-for="r in [0.5, 0.75, 1, 1.25, 1.5, 2]" :key="r" :value="r">{{ r }}x</option></select>
        <button @click="fullscreen">⛶</button>
      </div>
      <div v-if="showPrefs" class="btns" style="background:#000a;padding:.4rem;border-radius:8px">
        <label>{{ t('size') }} <input v-model.number="prefs.size" type="range" min="60" max="220" /></label>
        <label>{{ t('position') }} <input v-model.number="prefs.bottom" type="range" min="0" max="60" /></label>
        <button @click="prefs.faFirst = !prefs.faFirst">{{ t('swapOrder') }}</button>
      </div>
    </div>
  </div>
</template>
