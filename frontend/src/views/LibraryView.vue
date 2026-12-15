<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import Button from '../components/Button.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import Menu from '../components/Menu.vue'
import ContinueShelf from '../components/ContinueShelf.vue'
import EmptyState from '../components/EmptyState.vue'
import Shelf from '../components/Shelf.vue'
import VideoCard from '../components/VideoCard.vue'
import WordField from '../components/WordField.vue'
import { t } from '../i18n'
import OfflineNote from '../components/OfflineNote.vue'
import { engineRecoveries, internet } from '../lib/connection'
import { pickAll, togglePick } from '../lib/selection'
import { formatTime } from '../lib/cues'
import { comprehension, loadComprehension } from '../learningStore'
import { sortByComprehension } from '../lib/wordStatus'
import { resumePercent } from '../lib/playerLogic'
import { categoryShelves, continueWatching } from '../lib/shelves'
import { COMP_STEPS, EMPTY_FILTERS, filtersToQuery, hasLocalFilters, matchesFilters, parseFilters, sameFilters, type LibraryFilters, type WatchFilter } from '../lib/libraryFilter'
import { onJobFinished } from '../stores'
import { videosChanged } from '../videoActions'
import { notify, quietError, toastError } from '../toasts'
import type { NameCount, Playlist, Video } from '../types'

const videos = ref<Video[]>([])
const cats = ref<NameCount[]>([])
const tags = ref<NameCount[]>([])
const lists = ref<Playlist[]>([])
const route = useRoute(); const router = useRouter()
const filters = ref<LibraryFilters>(parseFilters(route.query))  // the URL query is the source of truth (shareable, back button works)
const q = computed({ get: () => filters.value.q, set: (v: string) => { filters.value = { ...filters.value, q: v } } })
const category = computed({ get: () => filters.value.category, set: (v: string) => { filters.value = { ...filters.value, category: v } } })
const tag = computed({ get: () => filters.value.tag, set: (v: string) => { filters.value = { ...filters.value, tag: v } } })
const sort = computed({ get: () => filters.value.sort, set: (v: LibraryFilters['sort']) => { filters.value = { ...filters.value, sort: v } } })
const setFilter = <K extends keyof LibraryFilters>(k: K, v: LibraryFilters[K]) => { filters.value = { ...filters.value, [k]: v } }
watch(filters, (f) => { if (route.path === '/' && !sameFilters(f, parseFilters(route.query))) void router.replace({ query: filtersToQuery(f) }) })
watch(() => route.query, (qy) => { if (route.path !== '/') return  // leaving the page must not rewrite the next URL
  const f = parseFilters(qy); if (!sameFilters(f, filters.value)) filters.value = f })
const statusOptions: { id: WatchFilter; label: string }[] = [
  { id: '', label: 'ln_filterAll' }, { id: 'unwatched', label: 'ln_filterUnwatched' }, { id: 'progress', label: 'ln_filterProgress' }, { id: 'watched', label: 'ln_filterWatched' }]
const visible = computed(() => videos.value.filter((v) => matchesFilters(v, filters.value, comprehension)))
const sorted = computed(() => sortByComprehension(visible.value, sort.value, comprehension))
const url = ref(''); const path = ref(''); const showAdd = ref(false)
const loading = ref(true)
let ctl: AbortController | null = null
let seq = 0

const filtering = computed(() => !!(q.value || category.value || tag.value) || hasLocalFilters(filters.value))
const resumeList = computed(() => (filtering.value ? [] : continueWatching(videos.value)))
const hero = computed(() => (filtering.value ? undefined : resumeList.value[0] ?? videos.value.find((v) => v.playable)))
const shelves = computed(() => (filtering.value ? [] : categoryShelves(videos.value)))

async function load(): Promise<void> {
  ctl?.abort()                       // a newer query supersedes the older one
  ctl = new AbortController()
  const mine = ++seq
  try {
    const r = await api.videos({ q: q.value, category: category.value, tag: tag.value }, ctl.signal)
    if (mine === seq) { videos.value = r; loading.value = false }  // a late response never overwrites newer state
  } catch (e) { if ((e as Error).name !== 'AbortError') { quietError(e); loading.value = false } }  // background refresh: keep what is shown, the status icon explains
}
async function loadFacets(): Promise<void> {
  [cats.value, tags.value, lists.value] = await Promise.all([api.categories(), api.tags(), api.playlists()])
}
let timer: number | undefined
watch(engineRecoveries, () => { void load(); void loadFacets().catch(() => undefined) })  // the engine came back: reload what could not load
watch(videosChanged, () => { void load(); void loadFacets() })  // a menu deleted or changed a video
watch([q, category, tag], () => { clearTimeout(timer); timer = window.setTimeout(load, 250) })
const off = onJobFinished(() => { void load(); void loadFacets() })
onMounted(() => { void load(); void loadFacets().catch(() => undefined); void loadComprehension() })
onBeforeUnmount(() => { off(); ctl?.abort(); clearTimeout(timer) })

// Bulk selection: the set only ever holds ids that are still visible, so a filter change never acts on hidden videos.
const selecting = ref(false)
const picked = ref<Set<number>>(new Set())
const confirmDelete = ref(false)
const bulkBusy = ref(false)
const pickedIds = computed(() => sorted.value.filter((v) => picked.value.has(v.id)).map((v) => v.id))
watch(sorted, () => { picked.value = new Set(pickedIds.value) })
function toggleSelect(): void { selecting.value = !selecting.value; picked.value = new Set() }
const onPick = (id: number): void => { picked.value = togglePick(picked.value, id) }
const listItems = computed(() => lists.value.map((p) => ({ id: 'pl:' + p.id, label: p.name, icon: 'playlist' as const })))
// One request per video, all settled: a failure on one never hides the others. Absolute operations, so a retry is harmless.
async function bulk(run: (id: number) => Promise<unknown>): Promise<void> {
  if (bulkBusy.value || !pickedIds.value.length) return
  bulkBusy.value = true
  try {
    const res = await Promise.allSettled(pickedIds.value.map(run))
    const failed = res.filter((r) => r.status === 'rejected' && (r.reason as { status?: number })?.status !== 409).length
    if (failed) notify('error', t('ui_bulkPartial')); else notify('success', t('ui_bulkDone'))
    picked.value = new Set(); videosChanged.value++
  } finally { bulkBusy.value = false; confirmDelete.value = false }
}
const bulkPlaylist = (id: string): Promise<void> => bulk((vid) => api.addToPlaylist(Number(id.slice(3)), vid))

async function submit(): Promise<void> {
  try { await api.download(url.value); url.value = ''; showAdd.value = false; notify('success', t('queued')) } catch (e) { toastError(e) }
}
async function importPath(): Promise<void> {
  try { await api.importPath(path.value); path.value = ''; await load() } catch (e) { toastError(e) }
}
async function upload(e: Event): Promise<void> {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  try { await api.upload(f); await load() } catch (x) { toastError(x) }
}
</script>

<template>
  <div class="library">
    <section v-if="hero" class="hero on-dark" data-testid="hero">
      <div class="hero-bg" :style="hero.has_thumb ? { backgroundImage: `url(/api/videos/${hero.id}/thumb)` } : {}" />
      <div class="hero-shade" />
      <WordField :strength="1.6" :density="1.2" />
      <div class="hero-body">
        <p class="kicker">{{ resumePercent(hero.position, hero.duration) ? t('continueWatching') : t('latest') }}</p>
        <h1>{{ hero.title }}</h1>
        <p class="muted">
          {{ formatTime(hero.duration) }}
          <span v-for="s in hero.subtitles" :key="s.lang" class="chip" :class="s.kind">{{ s.lang.toUpperCase() }}</span>
        </p>
        <div v-if="resumePercent(hero.position, hero.duration)" class="hero-progress"><i :style="{ width: resumePercent(hero.position, hero.duration) + '%' }" /></div>
        <Button variant="primary" icon="play" :to="`/watch/${hero.id}`">{{ resumePercent(hero.position, hero.duration) ? t('resume') : t('play') }}</Button>
      </div>
    </section>

    <div class="page-head">
      <h1>{{ t('library') }} <span v-if="videos.length" class="count">{{ videos.length }}</span></h1>
      <div class="row">
        <Button v-if="videos.length" :pressed="selecting" icon="check-circle" data-testid="select-toggle" @click="toggleSelect">{{ selecting ? t('ui_selectDone') : t('ui_select') }}</Button>
        <Button variant="primary" icon="plus" :pressed="showAdd" @click="showAdd = !showAdd">{{ t('addVideo') }}</Button>
      </div>
    </div>

    <div class="toolbar">
      <input v-model="q" class="search" type="search" :placeholder="t('search')" :aria-label="t('search')" />
      <select v-model="category" :aria-label="t('categories')"><option value="">{{ t('allCategories') }}</option><option v-for="c in cats" :key="c.name" :value="c.name">{{ c.name }} ({{ c.count }})</option></select>
      <select v-model="tag" :aria-label="t('tags')"><option value="">{{ t('allTags') }}</option><option v-for="g in tags" :key="g.name" :value="g.name">{{ g.name }} ({{ g.count }})</option></select>
      <select v-model="sort" :aria-label="t('ln_sort')" data-testid="sort"><option value="newest">{{ t('ln_sortNewest') }}</option><option value="comprehension-high">{{ t('ln_sortHigh') }}</option><option value="comprehension-low">{{ t('ln_sortLow') }}</option></select>
    </div>

    <div class="filters" role="group" :aria-label="t('ln_filterStatus')" data-testid="filters">
      <span class="seg" role="group" :aria-label="t('ui_status')"><button v-for="o in statusOptions" :key="o.id" type="button" :aria-pressed="filters.status === o.id" :data-testid="'status-' + (o.id || 'all')" @click="setFilter('status', o.id)">{{ t(o.label) }}</button></span>
      <label class="opt"><input type="checkbox" :checked="filters.short" data-testid="f-short" @change="setFilter('short', ($event.target as HTMLInputElement).checked)" /> {{ t('ln_filterShort') }}</label>
      <label class="opt"><input type="checkbox" :checked="filters.fa" data-testid="f-fa" @change="setFilter('fa', ($event.target as HTMLInputElement).checked)" /> {{ t('ln_filterFa') }}</label>
      <label class="opt">{{ t('ln_filterComp') }}
        <select :value="filters.comp" data-testid="f-comp" @change="setFilter('comp', Number(($event.target as HTMLSelectElement).value))"><option :value="0">{{ t('ln_filterAny') }}</option><option v-for="c in COMP_STEPS" :key="c" :value="c">{{ c }}%</option></select></label>
      <Button v-if="hasLocalFilters(filters)" size="sm" icon="close" @click="filters = { ...EMPTY_FILTERS, q, category, tag, sort }">{{ t('ln_clearFilters') }}</Button>
    </div>

    <div v-if="showAdd || !videos.length && !loading" class="add-box">
      <form class="row" @submit.prevent="submit">
        <input v-model="url" class="grow" dir="ltr" :placeholder="t('pasteUrl')" data-testid="url-input" required />
        <Button variant="primary" type="submit" icon="download" :disabled="!url.trim() || internet === 'offline'">{{ t('download') }}</Button>
      </form>
      <OfflineNote />
      <form class="row" @submit.prevent="importPath">
        <input v-model="path" class="grow" dir="ltr" :placeholder="t('localPath')" />
        <Button type="submit" icon="folder" :disabled="!path.trim()">{{ t('importFile') }}</Button>
        <input type="file" accept="video/*,.mkv" @change="upload" />
      </form>
    </div>

    <div v-if="selecting" class="sel-bar" role="toolbar" :aria-label="t('ui_select')" data-testid="sel-bar">
      <strong>{{ picked.size }} {{ t('ui_selected') }}</strong>
      <Button size="sm" @click="picked = pickAll(sorted.map((v) => v.id))">{{ t('ui_selectAll') }}</Button>
      <span class="grow" />
      <Button size="sm" icon="check" :disabled="!picked.size || bulkBusy" @click="bulk((id) => api.setWatched(id, true))">{{ t('ui_bulkWatched') }}</Button>
      <Menu :items="listItems" :label="t('ui_bulkPlaylist')" icon="playlist-add" size="sm" @select="bulkPlaylist" />
      <Button size="sm" variant="danger" icon="delete" :disabled="!picked.size || bulkBusy" data-testid="bulk-delete" @click="confirmDelete = true">{{ t('ui_bulkDelete') }}</Button>
    </div>

    <div v-if="loading" class="skel-grid" aria-busy="true" :aria-label="t('ui_loadingLib')"><div v-for="i in 8" :key="i" :style="{ animationDelay: i * 40 + 'ms' }"><div class="skel" /><div class="skel line" /></div></div>

    <EmptyState v-else-if="!videos.length && !filtering" :title="t('emptyTitle')" :hint="t('empty')"><Button variant="primary" icon="plus" @click="showAdd = true">{{ t('ui_emptyAdd') }}</Button></EmptyState>
    <EmptyState v-else-if="!videos.length || !visible.length" icon="search" :title="t('noResults')" />

    <template v-else>
      <ContinueShelf v-if="!filtering" />
      <Shelf v-if="lists.length && !filtering" :title="t('playlists')" to="/playlists">
        <router-link v-for="p in lists" :key="p.id" :to="`/playlists/${p.id}`" class="list-chip"><strong>{{ p.name }}</strong><span class="muted">{{ p.count }}</span></router-link>
      </Shelf>
      <Shelf v-for="s in shelves" :key="s.key" :title="s.title"><VideoCard v-for="v in s.videos" :key="v.id" :video="v" /></Shelf>
      <section class="shelf">
        <header><h2>{{ filtering ? t('results') : t('allVideos') }}</h2></header>
        <div class="grid"><VideoCard v-for="v in sorted" :key="v.id" :video="v" :selecting="selecting" :picked="picked.has(v.id)" @pick="onPick" /></div>
      </section>
    </template>
    <ConfirmDialog v-model:open="confirmDelete" :title="t('ui_bulkDeleteTitle')" :body="t('ui_bulkDeleteBody')" :confirm-label="t('ui_bulkDelete')" danger :busy="bulkBusy" @confirm="bulk((id) => api.deleteVideo(id))" />
  </div>
</template>
