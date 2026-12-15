<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, CLIENT_HEADER } from '../api'
import { onExternalClick, safeHttpUrl } from '../lib/safeUrl'
import ChipInput from '../components/ChipInput.vue'
import BrandLoader from '../components/BrandLoader.vue'
import Button from '../components/Button.vue'
import ProgressButton from '../components/ProgressButton.vue'
import VideoMenu from '../components/VideoMenu.vue'
import TranscriptPanel from '../components/TranscriptPanel.vue'
import VideoPlayer from '../components/VideoPlayer.vue'
import WordPopover from '../components/WordPopover.vue'
import { applyOffsetPref, downloadSubtitle, useExport } from '../exports'
import { learningApi } from '../learningApi'
import type { Bookmark, Offsets, SpriteInfo, WordPick } from '../learningTypes'
import { comprehension as scores } from '../learningStore'
import { shiftCues } from '../lib/offset'
import { loadBlur, saveBlur } from '../lib/blur'
import { buildRows } from '../lib/transcript'
import { openMini, shouldMini } from '../miniplayer'
import TranslationPanel from '../components/TranslationPanel.vue'
import VideoInsights from '../components/VideoInsights.vue'
import CommunitySubtitles from '../components/CommunitySubtitles.vue'
import VideoSharing from '../components/VideoSharing.vue'
import { t } from '../i18n'
import { formatTime, parseCues, type Cue } from '../lib/cues'
import AutoplayCountdown from '../components/AutoplayCountdown.vue'
import { useCountdown } from '../lib/countdown'
import { videosChanged } from '../videoActions'
import { onJobFinished, useJob } from '../stores'
import { guard, notify, toastError } from '../toasts'
import type { Chapter, PlaylistDetail, Video } from '../types'

const props = defineProps<{ id: string }>()
const route = useRoute(); const router = useRouter()
const video = ref<Video | null>(null)
const faMain = ref<Cue[]>([]); const faYt = ref<Cue[]>([]); const en = ref<Cue[]>([])
const faPref = ref<'fa' | 'fa-yt'>((localStorage.getItem('pardeh.faTrack') as 'fa' | 'fa-yt') || 'fa')
const playlist = ref<PlaylistDetail | null>(null)
const theater = ref(localStorage.getItem('pardeh.theater') === '1')
const toggleTheater = () => { theater.value = !theater.value; localStorage.setItem('pardeh.theater', theater.value ? '1' : '0') }
const autoplay = ref(localStorage.getItem('pardeh.autoplay') !== '0')
watch(autoplay, (v) => localStorage.setItem('pardeh.autoplay', v ? '1' : '0'))
const cats = ref<string[]>([]); const tagList = ref<string[]>([])
const catSuggest = ref<string[]>([]); const tagSuggest = ref<string[]>([])
const startAt = ref(0)
const mp3 = useExport('mp3', () => Number(props.id))
const mkv = useExport('mkv', () => Number(props.id))
function onExport(id: string): void {
  if (id === 'mkv') { void mkv.start(); return }
  const [, fmt, lang] = id.split(':')
  void downloadSubtitle(Number(props.id), lang, fmt as 'srt' | 'vtt')
}
const blurFa = ref(loadBlur(Number(props.id)))
const setBlur = (on: boolean) => { blurFa.value = on; saveBlur(Number(props.id), on) }  // per video
const player = ref<InstanceType<typeof VideoPlayer>>()
const bookmarks = ref<Bookmark[]>([])
const offsets = ref<Offsets>({})
const sprite = ref<SpriteInfo | null>(null)
const chapters = ref<Chapter[]>([])  // marks on the seek bar; the chapter list card loads its own copy to edit
const panelCollapsed = ref(localStorage.getItem('pardeh.transcript') === '0')
const togglePanel = () => { panelCollapsed.value = !panelCollapsed.value; localStorage.setItem('pardeh.transcript', panelCollapsed.value ? '0' : '1') }
const statuses = ref<Record<string, string>>({})
const comprehensionPct = computed(() => scores[Number(props.id)] ?? null)
let statusCtl: AbortController | null = null
async function refreshStatuses(): Promise<void> {  // newest request wins; a late answer is dropped
  statusCtl?.abort(); statusCtl = new AbortController()
  const signal = statusCtl.signal; const id = Number(props.id)
  try {
    const [s, c] = await Promise.all([learningApi.wordStatuses(id, signal), learningApi.comprehension(id, signal)])
    if (!signal.aborted) { statuses.value = s; scores[id] = c.percent }
  } catch { /* statuses are an enhancement */ }
}
let aux = new AbortController()
let spriteTimer = 0
let ctl = new AbortController()

async function loadSubs(v: Video): Promise<void> {
  ctl.abort(); ctl = new AbortController()           // stale subtitle responses from a previous video are dropped
  const signal = ctl.signal
  let f: string | null; let y: string | null; let e: string | null
  try { [f, y, e] = await Promise.all([api.subtitleText(v.id, 'fa', signal), api.subtitleText(v.id, 'fa-yt', signal), api.subtitleText(v.id, 'en', signal)]) } catch (x) {
    if ((x as Error).name === 'AbortError') return  // superseded by a newer load
    throw x
  }
  if (signal.aborted || video.value?.id !== v.id) return
  faMain.value = f ? parseCues(f) : []; faYt.value = y ? parseCues(y) : []; en.value = e ? parseCues(e) : []
}
const communityKey = ref(0)  // bumps when local subtitles changed so the community picker re-reads what exists locally
async function onCommunityApplied(): Promise<void> {
  if (!video.value) return
  const v = await api.video(video.value.id).catch(() => null)
  if (v && v.id === Number(props.id)) { video.value = v; await loadSubs(v); communityKey.value++ }
}
async function load(): Promise<void> {
  try {
    const v = await api.video(Number(props.id))
    video.value = v
    const t0 = Number(route.query.t)  // ?t= deep link (search results) wins over the saved position
    startAt.value = route.query.t !== undefined && Number.isFinite(t0) && t0 >= 0 ? t0 : v.position
    cats.value = [...v.categories]; tagList.value = [...v.tags]
    if (route.query.pl) playlist.value = await api.playlist(Number(route.query.pl))
    void loadAux(v)
    await loadSubs(v)
    void Promise.all([api.categories(), api.tags()]).then(([c, g]) => { catSuggest.value = c.map((x) => x.name); tagSuggest.value = g.map((x) => x.name) }).catch(() => undefined)
  } catch (e) { toastError(e, () => { void load() }) }
}
let finishSeq = 0
let unmounted = false
const off = onJobFinished(() => {
  if (!video.value) return
  const id = video.value.id
  const mine = ++finishSeq
  // Results count only while this page still shows the same video and no newer refresh started (also after unmount).
  const current = (): boolean => !unmounted && mine === finishSeq && video.value?.id === id
  void api.video(id).then((v) => { if (!current()) return; video.value = v; return loadSubs(v) }).catch(() => undefined)
  void api.chapters(id).then((c) => { if (current()) chapters.value = c.chapters }).catch(() => undefined)
})
onMounted(load)
onBeforeUnmount(() => {
  unmounted = true; off(); ctl.abort(); aux.abort(); statusCtl?.abort(); clearTimeout(spriteTimer); flushOffsets(); lookupCtl?.abort()  // a pending offset edit is saved, not dropped, when leaving
  const snap = player.value?.snapshot()  // a playing video continues in the corner when leaving for another page
  if (video.value && shouldMini(snap, router.currentRoute.value.path)) {
    openMini({ id: video.value.id, title: video.value.title, src: `/api/videos/${video.value.id}/stream`, position: snap!.time, poster: video.value.has_thumb ? `/api/videos/${video.value.id}/thumb` : undefined })
  }
})

/** Bookmarks, sync offsets and the seek-bar sprite: loaded in parallel, dropped if the video changed meanwhile. */
async function loadAux(v: Video): Promise<void> {
  aux.abort(); aux = new AbortController(); clearTimeout(spriteTimer)
  const signal = aux.signal
  const [b, o] = await Promise.all([learningApi.bookmarks(v.id, signal).catch(() => []), learningApi.offsets(v.id, signal).catch(() => ({}))])
  if (signal.aborted) return
  bookmarks.value = b; offsets.value = o
  void api.chapters(v.id, signal).then((c) => { if (!signal.aborted) chapters.value = c.chapters }).catch(() => undefined)
  let tries = 0
  const poll = async (): Promise<void> => {  // the sprite is generated lazily: ask again until ready
    const s = await learningApi.sprite(v.id, signal).catch(() => null)
    if (signal.aborted) return
    sprite.value = s
    if (s?.status === 'pending' && ++tries < 40) spriteTimer = window.setTimeout(poll, 3000)
  }
  void poll()
  void refreshStatuses()
}

// ---- sync offsets (absolute values, saved in order after a short pause) ----------------
let offsetTimer = 0
let offsetChain: Promise<unknown> = Promise.resolve()
const dirty = new Map<string, { id: number; track: string; value: number }>()  // keyed per video+track: the last value wins
function flushOffsets(): void {
  clearTimeout(offsetTimer)
  for (const d of dirty.values()) offsetChain = offsetChain.then(() => learningApi.setOffset(d.id, d.track, d.value)).catch((e) => toastError(e))
  dirty.clear()
}
function setOffset(track: string, value: number): void {
  offsets.value = { ...offsets.value, [track]: value }
  const id = idNum()
  dirty.set(`${id}:${track}`, { id, track, value })
  clearTimeout(offsetTimer)
  offsetTimer = window.setTimeout(flushOffsets, 500)
}

// ---- bookmarks -------------------------------------------------------------
const addBookmark = (at?: number) => guard(async () => {
  const b = await learningApi.addBookmark(idNum(), at ?? player.value?.time ?? 0)
  if (!bookmarks.value.some((x) => x.id === b.id)) bookmarks.value = [...bookmarks.value, b].sort((x, y) => x.at_ms - y.at_ms)
  notify('success', t('ln_bookmarkAdded'))
})
const noteBookmark = (id: number, note: string) => guard(async () => {
  const b = await learningApi.noteBookmark(idNum(), id, note)
  bookmarks.value = bookmarks.value.map((x) => (x.id === id ? b : x))
})
const removeBookmark = (id: number) => guard(async () => { await learningApi.deleteBookmark(idNum(), id); bookmarks.value = bookmarks.value.filter((x) => x.id !== id) })

// ---- word meaning popover ---------------------------------------------------
const pick = ref<WordPick | null>(null)
const lookup = ref<{ state: 'loading' | 'ready' | 'error'; meaning: string; saved: boolean; saving: boolean }>({ state: 'loading', meaning: '', saved: false, saving: false })
let lookupCtl: AbortController | null = null
let lookupSeq = 0
let resumeAfter = false
async function openWord(p: WordPick): Promise<void> {
  if (!pick.value) resumeAfter = player.value?.snapshot().playing ?? false
  player.value?.pause()
  pick.value = p
  await runLookup(p.word)
}
async function runLookup(word: string): Promise<void> {
  lookupCtl?.abort(); lookupCtl = new AbortController()
  const mine = ++lookupSeq  // a slow answer for an older word never replaces the newer word
  lookup.value = { state: 'loading', meaning: '', saved: false, saving: false }
  try {
    const r = await learningApi.lookup(word, lookupCtl.signal)
    if (mine === lookupSeq) lookup.value = { ...lookup.value, state: 'ready', meaning: r.meaning }
  } catch (e) { if (mine === lookupSeq && (e as Error).name !== 'AbortError') lookup.value = { ...lookup.value, state: 'error' } }
}
async function saveWord(): Promise<void> {
  const p = pick.value
  if (!p || lookup.value.saving || lookup.value.saved) return
  lookup.value.saving = true
  try {
    await learningApi.saveWord({ word: p.word, meaning: lookup.value.meaning, sentence: p.sentence, sentence_fa: p.sentenceFa, video_id: idNum(), at: p.time })
    if (pick.value === p) lookup.value.saved = true
    void refreshStatuses()
  } catch (e) { toastError(e) } finally { lookup.value.saving = false }
}
async function markKnown(): Promise<void> {
  const p = pick.value
  if (!p) return
  try { await learningApi.knownWord(p.word); closeWord(); await refreshStatuses() } catch (e) { toastError(e) }
}
function closeWord(): void {
  lookupCtl?.abort(); lookupSeq++; pick.value = null
  if (resumeAfter) player.value?.play()
  resumeAfter = false
}

// ---- cue editing -------------------------------------------------------------
async function editCue(e: { track: 'en' | 'fa'; index: number; text: string }): Promise<void> {
  const key = e.track === 'en' ? 'en' : faTrack.value
  const list = key === 'en' ? en : key === 'fa' ? faMain : faYt
  const cue = list.value[e.index]
  if (!cue) return
  try {
    const r = await learningApi.editCue(idNum(), key, e.index, e.text, cue.text)
    list.value = list.value.map((c, i) => (i === e.index ? { ...c, text: r.text } : c))
    video.value = await api.video(idNum())  // the track is now marked as edited
  } catch (x) {
    toastError(x)
    if (video.value) void loadSubs(video.value)  // stale data (409): reload the track
  }
}


const index = computed(() => playlist.value?.videos.findIndex((v) => v.id === Number(props.id)) ?? -1)
const neighbour = (d: number) => { const l = playlist.value?.videos ?? []; for (let i = index.value + d; i >= 0 && i < l.length; i += d) if (l[i].playable) return l[i]; return undefined }
const prev = computed(() => neighbour(-1)); const next = computed(() => neighbour(1))
const upNext = computed(() => (playlist.value?.videos ?? []).slice(Math.max(index.value, 0)))
const go = (v?: Video) => { if (v) void router.push({ path: `/watch/${v.id}`, query: route.query }) }
const countdown = useCountdown(5, () => go(next.value))
async function onEnded(): Promise<void> {
  if (video.value?.duration) await api.savePosition(video.value.id, video.value.duration).catch(() => undefined)  // the end counts as watched
  void refreshVideo()
  if (autoplay.value && next.value) countdown.start()
}
async function refreshVideo(): Promise<void> {
  try { const v = await api.video(idNum()); if (v.id === idNum()) video.value = v } catch { /* the badge is optional */ }
}
watch(videosChanged, () => { void refreshVideo() })  // "mark watched" from the menu
watch(() => props.id, () => countdown.cancel())  // a manual jump to another video drops a pending autoplay

let saving = false
async function savePos(sec: number): Promise<void> {
  if (saving) return; saving = true
  try { await api.savePosition(Number(props.id), sec) } catch { /* best effort, not worth a toast */ } finally { saving = false }
}

const faTracks = computed(() => (['fa', 'fa-yt'] as const).filter((k) => video.value?.subtitles.some((s) => s.lang === k)))
const faTrack = computed(() => (faTracks.value.includes(faPref.value) ? faPref.value : faTracks.value[0] ?? 'fa'))
const faRaw = computed(() => (faTrack.value === 'fa' ? faMain.value : faYt.value))
const fa = computed(() => shiftCues(faRaw.value, offsets.value[faTrack.value] ?? 0))
const enShifted = computed(() => shiftCues(en.value, offsets.value.en ?? 0))
const rows = computed(() => buildRows(enShifted.value, fa.value))
const setFaTrack = (k: 'fa' | 'fa-yt') => { faPref.value = k; localStorage.setItem('pardeh.faTrack', k) }
const srcLabel = (s: { lang: string; kind: string; provider?: string | null }) => t('src_' + s.kind) + (s.kind === 'translated' && s.provider ? ` (${s.provider})` : '')
// The original track: English, or a Persian transcript made from Persian speech (kind 'generated'); both can be regenerated.
const hasEn = computed(() => video.value?.subtitles.some((s) => s.lang === 'en' || (s.lang === 'fa' && s.kind === 'generated')) ?? false)
const idNum = () => Number(props.id)
const genP = useJob(idNum, 'transcribe'); const trP = useJob(idNum, 'translate'); const subP = useJob(idNum, 'subtitles')
const regenerate = () => guard(async () => { if (!hasEn.value || confirm(t('regenConfirm'))) await api.generate(video.value!.id) })

const sourceUrl = computed(() => safeHttpUrl(video.value?.source_url))  // only http(s) may become a link
const sourceHost = computed(() => { try { return sourceUrl.value ? new URL(sourceUrl.value).hostname.replace(/^www\./, '') : '' } catch { return '' } })
async function saveMeta(): Promise<void> {
  const v = await guard(() => api.patchVideo(Number(props.id), { categories: cats.value, tags: tagList.value }))
  if (v) { video.value = v; void api.categories().then((c) => { catSuggest.value = c.map((x) => x.name) }) }
}
const remove = () => guard(async () => { if (confirm(t('deleteConfirm'))) { await api.deleteVideo(Number(props.id)); await router.push('/') } })
const delSub = (lang: string) => guard(async () => { if (confirm(t('deleteConfirm'))) { await fetch(`/api/videos/${props.id}/subtitles/${lang}`, { method: 'DELETE', headers: CLIENT_HEADER }); video.value = await api.video(idNum()); await loadSubs(video.value) } })
</script>

<template>
  <div v-if="video" class="watch withside" :class="{ theater, withlist: !!playlist, 'panel-collapsed': panelCollapsed }">
    <section class="stage">
      <VideoPlayer v-if="video.playable" ref="player" :src="`/api/videos/${video.id}/stream`" :poster="video.has_thumb ? `/api/videos/${video.id}/thumb` : undefined"
        :fa="fa" :en="enShifted" :bookmarks="bookmarks" :chapters="chapters" :sprite="sprite" :offsets="offsets" :fa-tracks="faTracks" :fa-track="faTrack" :start-at="startAt" :has-prev="!!prev" :has-next="!!next" :autoplay="autoplay" :theater="theater"
        @fa-track="setFaTrack" @ended="onEnded" @next="go(next)" @prev="go(prev)" @position="savePos" @theater="toggleTheater"
        @word="openWord" @bookmark="addBookmark" @offset="setOffset" :blur-fa="blurFa" :statuses="statuses" :title="video.title" @blur-fa="setBlur" />
      <p v-else class="muted pending-note">{{ t('pending') }}</p>
      <AutoplayCountdown v-if="countdown.left.value !== null && next" :title="next.title" :left="countdown.left.value" @cancel="countdown.cancel" @now="countdown.cancel(); go(next)" />

      <!-- Slot: subtitle-source area (community subtitle picker, source badges). Empty means hidden. -->
      <div class="stage-tools" data-slot="subtitle-source">
        <CommunitySubtitles v-if="video.youtube_id" :video-id="video.id" :refresh-key="communityKey" @applied="onCommunityApplied" />
      </div>

      <div class="info">
        <div class="watch-head"><h1 class="watch-title">{{ video.title }}</h1><VideoMenu :video="video" on-watch-page @deleted="router.push('/')" @export="onExport" /></div>
        <p class="meta-line muted">
          <span v-if="video.duration">{{ formatTime(video.duration) }}</span>
          <a v-if="sourceUrl" :href="sourceUrl" target="_blank" rel="noopener noreferrer" dir="ltr" @click="onExternalClick($event, sourceUrl)">{{ sourceHost }} ↗</a>
          <span v-else>{{ t('localFile') }}</span>
          <span v-if="comprehensionPct !== null" class="chip comp" :title="t('ln_comprehension')" data-testid="comp-chip">{{ comprehensionPct }}% {{ t('ln_understood') }}</span>
          <span v-for="c in video.categories" :key="c" class="chip plain">{{ c }}</span>
        </p>
      </div>

      <div class="cards">
        <VideoInsights :video-id="video.id" :duration="video.duration" />
        <section class="card-s">
          <h2>{{ t('subtitles') }}</h2>
          <ul class="tracklist-s">
            <li v-for="s in video.subtitles" :key="s.lang">
              <span class="chip" :class="s.kind">{{ s.lang === 'fa-yt' ? 'FA' : s.lang.toUpperCase() }}</span>
              <span class="grow">{{ srcLabel(s) }}</span>
              <Button variant="ghost" size="sm" data-testid="dl-srt" @click="downloadSubtitle(video.id, s.lang, 'srt')">SRT</Button>
              <Button variant="ghost" size="sm" data-testid="dl-vtt" @click="downloadSubtitle(video.id, s.lang, 'vtt')">VTT</Button>
              <Button variant="ghost" size="sm" round icon="delete" :label="t('delete')" @click="delSub(s.lang)" />
            </li>
            <li v-if="!video.subtitles.length" class="muted">{{ t('noSub') }}</li>
          </ul>
          <label v-if="video.subtitles.length" class="small muted"><input v-model="applyOffsetPref" type="checkbox" data-testid="apply-offset" /> {{ t('ln_applyOffset') }}</label>
          <div class="actions">
            <ProgressButton icon="subtitles" :label="hasEn ? t('regenWhisper') : t('generateEn')" :progress="genP" :disabled="!video.playable" @start="regenerate" />
            <ProgressButton icon="translate" :label="t('translateFa')" :progress="trP" :disabled="!video.playable" primary @start="guard(() => api.translate(video!.id))" />
            <ProgressButton icon="headphones" :label="t('ln_exportMp3')" :progress="mp3.progress.value" :disabled="!video.playable" @start="mp3.start" />
            <ProgressButton icon="video" :label="t('ln_exportMkv')" :progress="mkv.progress.value" :disabled="!video.playable || !video.subtitles.length" @start="mkv.start" />
            <ProgressButton v-if="video.source_url" icon="refresh" :label="t('fetchSubsAgain')" :progress="subP" @start="guard(() => api.fetchSubs(video!.id))" />
          </div>
          <TranslationPanel :video-id="video.id" :has-fa="video.subtitles.some(x => x.lang === 'fa')" />
        </section>

        <VideoSharing v-if="video.youtube_id" :video="video" @changed="(v) => (video = v)" />

        <section id="organize" class="card-s">
          <h2>{{ t('organize') }}</h2>
          <label class="field">{{ t('categories') }}<ChipInput v-model="cats" :suggestions="catSuggest" :label="t('categories')" :placeholder="t('addCategory')" @update:model-value="saveMeta" /></label>
          <label class="field">{{ t('tags') }}<ChipInput v-model="tagList" :suggestions="tagSuggest" :label="t('tags')" :placeholder="t('addTag')" @update:model-value="saveMeta" /></label>
          <div class="danger-zone"><Button variant="danger" size="sm" icon="delete" @click="remove">{{ t('deleteVideo') }}</Button></div>
        </section>
      </div>
    </section>

    <div class="side">
      <TranscriptPanel v-if="video.playable" :rows="rows" :time="player?.time ?? 0" :bookmarks="bookmarks" :collapsed="panelCollapsed" :can-edit-fa="faTrack === 'fa'" :blur-fa="blurFa" :statuses="statuses"
        @toggle="togglePanel" @seek="player?.seek($event)" @word="openWord" @edit="editCue"
        @bookmark-add="addBookmark()" @bookmark-delete="removeBookmark" @bookmark-note="noteBookmark" />
    <aside v-if="playlist" class="rail-up">
      <div class="row"><strong class="grow">{{ playlist.name }}</strong><label class="small muted"><input v-model="autoplay" type="checkbox" /> {{ t('autoplay') }}</label></div>
      <p class="small muted">{{ t('upNext') }}</p>
      <router-link v-for="v in upNext" :key="v.id" class="pl-item" :class="{ current: v.id === video.id }" :to="{ path: `/watch/${v.id}`, query: route.query }">
        <img v-if="v.has_thumb" :src="`/api/videos/${v.id}/thumb`" alt="" /><span v-else class="ph nothumb" />
        <span class="pl-t"><span class="small">{{ v.title }}</span><span class="small muted">{{ formatTime(v.duration) }}</span></span>
      </router-link>
    </aside>
    </div>
    <WordPopover v-if="pick" :pick="pick" :state="lookup.state" :meaning="lookup.meaning" :saved="lookup.saved" :saving="lookup.saving"
      @save="saveWord" @known="markKnown" @close="closeWord" @retry="runLookup(pick.word)" />
  </div>
  <BrandLoader v-else />
</template>
