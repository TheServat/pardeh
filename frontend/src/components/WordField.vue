<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { locale } from '../i18n'
import { theme } from '../lib/theme'
import { BG_PAIRS, bgOn, prefersReducedMotion } from '../lib/motion'

/**
 * The Pisheyar background motif: English and Persian subtitle words drift slowly in reading direction; now and then one lights amber and
 * turns into its pair. Only for non-reading surfaces (home hero, empty states, splash), never behind text people have to read.
 * Cost control: frame cap (~20 fps), device-pixel-ratio cap, few words, paused when the tab is hidden or the box is off screen,
 * one still frame under reduced motion, and nothing at all when the user turned the background off.
 */
const props = withDefaults(defineProps<{ strength?: number; density?: number }>(), { strength: 1, density: 1 })
const cvs = ref<HTMLCanvasElement>()
const FPS = 20
const DPR_MAX = 1.25

interface P { en: string; fa: string; fa_: boolean; x: number; y: number; v: number; s: number; a: number; w: number; tr: number }
let g: CanvasRenderingContext2D | null = null
let ps: P[] = []
let W = 0; let H = 0
let raf = 0; let last = 0; let lastSwap = 0
let visible = true
let ink = '141,133,247'; let amber = '245,154,78'
let ro: ResizeObserver | null = null
let io: IntersectionObserver | null = null
const rnd = (a: number, b: number) => a + Math.random() * (b - a)
const flow = () => (locale.value === 'fa' ? -1 : 1)
const font = (p: P) => `700 ${p.s}px Vazirmatn, system-ui, sans-serif`

function readColours(): void {
  const el = cvs.value; if (!el) return
  const cs = getComputedStyle(el)
  const rgb = (c: string, d: string) => { const m = /(\d+)[ ,]+(\d+)[ ,]+(\d+)/.exec(c); return m ? `${m[1]},${m[2]},${m[3]}` : d }
  ink = rgb(cs.getPropertyValue('--wf-ink'), ink); amber = rgb(cs.getPropertyValue('--wf-amber'), amber)
}
function spawn(p: P, first: boolean): void {
  const [en, fa] = BG_PAIRS[(Math.random() * BG_PAIRS.length) | 0]
  p.en = en; p.fa = fa; p.fa_ = Math.random() < 0.45; p.tr = 0
  const d = rnd(0.1, 0.5)
  p.s = Math.round(rnd(15, 24) * (0.75 + d)); p.v = rnd(3, 8) * (0.6 + d); p.a = rnd(0.07, 0.12)
  p.y = rnd(10, Math.max(20, H - 10))
  g!.font = font(p); p.w = g!.measureText(p.fa_ ? fa : en).width
  p.x = first ? rnd(-p.w, W) : flow() > 0 ? -p.w - 10 : W + 10
}
function size(): void {
  const el = cvs.value; if (!el || !g) return
  const r = el.getBoundingClientRect()
  W = Math.max(1, r.width); H = Math.max(1, r.height)
  const dpr = Math.min(devicePixelRatio || 1, DPR_MAX)
  el.width = Math.round(W * dpr); el.height = Math.round(H * dpr)
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  const n = Math.min(16, Math.max(5, Math.round((W * H) / 42000 * props.density)))
  ps.length = Math.min(ps.length, n)
  while (ps.length < n) { const p = {} as P; spawn(p, true); ps.push(p) }
}
function draw(now: number): void {
  if (!g) return
  g.clearRect(0, 0, W, H)
  g.textBaseline = 'alphabetic'; g.textAlign = 'left'
  for (const p of ps) {
    const e = p.tr ? (now - p.tr) / 1000 : -1
    let k = 0; let fNew = 0
    if (e >= 0) { k = e < 0.4 ? e / 0.4 : e < 2.2 ? 1 : Math.max(0, 1 - (e - 2.2)); fNew = Math.min(1, Math.max(0, (e - 0.5) / 0.5)) }
    g.font = font(p)
    const parts: [string, number, boolean][] = e >= 0 ? [[p.fa_ ? p.fa : p.en, 1 - fNew, p.fa_], [p.fa_ ? p.en : p.fa, fNew, !p.fa_]] : [[p.fa_ ? p.fa : p.en, 1, p.fa_]]
    for (const [txt, f, rtl] of parts) {
      if (f <= 0) continue
      g.direction = rtl ? 'rtl' : 'ltr'
      g.fillStyle = `rgba(${ink},${p.a * f * (1 - k) * props.strength})`; g.fillText(txt, p.x, p.y)
      if (k > 0) { g.fillStyle = `rgba(${amber},${0.3 * f * k * props.strength})`; g.fillText(txt, p.x, p.y) }
    }
  }
}
function step(now: number): void {
  const dt = Math.min(0.1, (now - last) / 1000); last = now
  const dir = flow()
  for (const p of ps) {
    p.x += dir * p.v * dt
    if (p.tr && now - p.tr > 3200) { p.fa_ = !p.fa_; p.tr = 0 }
    if (dir > 0 ? p.x > W + 10 : p.x < -p.w - 10) spawn(p, false)
  }
  if (now - lastSwap > 4500 && !ps.some((p) => p.tr)) {  // one translation at a time keeps it calm
    lastSwap = now
    const c = ps.filter((p) => p.x > 16 && p.x + p.w < W - 16)
    if (c.length) c[(Math.random() * c.length) | 0].tr = now
  }
  draw(now)
}
function loop(now: number): void {
  raf = 0
  if (!visible || document.hidden || !bgOn.value) return
  if (now - last >= 1000 / FPS - 2) step(now)
  raf = requestAnimationFrame(loop)
}
function run(): void {
  if (raf || !visible || document.hidden || !bgOn.value || prefersReducedMotion()) return
  last = performance.now(); raf = requestAnimationFrame(loop)
}
function still(): void {  // reduced motion: one frame with one word mid-translation
  const c = ps.find((p) => p.x > 16 && p.x + p.w < W - 16); if (c) c.tr = performance.now() - 1300
  draw(performance.now())
}
const redraw = () => { size(); readColours(); if (prefersReducedMotion()) still(); else draw(performance.now()) }

onMounted(() => {
  const el = cvs.value; if (!el) return
  g = el.getContext('2d')
  const start = () => {
    if (!cvs.value || !g) return  // no 2d canvas (very old webview): the field simply does not exist
    size(); readColours(); draw(performance.now())
    if (prefersReducedMotion()) still()
    if (typeof ResizeObserver !== 'undefined') { ro = new ResizeObserver(redraw); ro.observe(el) }
    if (typeof IntersectionObserver !== 'undefined') { io = new IntersectionObserver((en) => { visible = en[0].isIntersecting; if (visible) run() }); io.observe(el) }
    document.addEventListener('visibilitychange', run)
    run()
  }
  void (document.fonts?.ready ?? Promise.resolve()).then(start)
})
onBeforeUnmount(() => { cancelAnimationFrame(raf); ro?.disconnect(); io?.disconnect(); document.removeEventListener('visibilitychange', run) })
watch(bgOn, (v) => { if (v) run() })
watch(theme, () => requestAnimationFrame(() => { readColours(); draw(performance.now()) }))
</script>

<template><canvas v-show="bgOn" ref="cvs" class="word-field" aria-hidden="true" /></template>
