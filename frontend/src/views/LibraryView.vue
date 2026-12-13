<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import Button from '../components/Button.vue'
import ContinueShelf from '../components/ContinueShelf.vue'
import EmptyState from '../components/EmptyState.vue'
import Shelf from '../components/Shelf.vue'
import VideoCard from '../components/VideoCard.vue'
import { t } from '../i18n'
import { formatTime } from '../lib/cues'
import { comprehension, loadComprehension } from '../learningStore'
import { sortByComprehension, type SortKey } from '../lib/wordStatus'
import { resumePercent } from '../lib/playerLogic'
import { categoryShelves, continueWatching } from '../lib/shelves'
import { onJobFinished } from '../stores'
import { videosChanged } from '../videoActions'
import { notify, toastError } from '../toasts'
import type { NameCount, Playlist, Video } from '../types'

const videos = ref<Video[]>([])
const cats = ref<NameCount[]>([])
const tags = ref<NameCount[]>([])
const lists = ref<Playlist[]>([])
const q = ref(''); const category = ref(''); const tag = ref('')
const sort = ref<SortKey>('newest')
const sorted = computed(() => sortByComprehension(videos.value, sort.value, comprehension))
const url = ref(''); const path = ref(''); const showAdd = ref(false)
const loading = ref(true)
let ctl: AbortController | null = null
let seq = 0

const filtering = computed(() => !!(q.value || category.value || tag.value))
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
  } catch (e) { if ((e as Error).name !== 'AbortError') { toastError(e, () => { void load() }); loading.value = false } }
}
async function loadFacets(): Promise<void> {
  [cats.value, tags.value, lists.value] = await Promise.all([api.categories(), api.tags(), api.playlists()])
}
let timer: number | undefined
watch(videosChanged, () => { void load(); void loadFacets() })  // a menu deleted or changed a video
watch([q, category, tag], () => { clearTimeout(timer); timer = window.setTimeout(load, 250) })
const off = onJobFinished(() => { void load(); void loadFacets() })
onMounted(() => { void load(); void loadFacets().catch(() => undefined); void loadComprehension() })
onBeforeUnmount(() => { off(); ctl?.abort(); clearTimeout(timer) })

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
    <section v-if="hero" class="hero" data-testid="hero">
      <div class="hero-bg" :style="hero.has_thumb ? { backgroundImage: `url(/api/videos/${hero.id}/thumb)` } : {}" />
      <div class="hero-shade" />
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

    <div class="toolbar">
      <input v-model="q" class="search" :placeholder="t('search')" />
      <select v-model="category"><option value="">{{ t('allCategories') }}</option><option v-for="c in cats" :key="c.name" :value="c.name">{{ c.name }} ({{ c.count }})</option></select>
      <select v-model="sort" :aria-label="t('ln_sort')" data-testid="sort"><option value="newest">{{ t('ln_sortNewest') }}</option><option value="comprehension-high">{{ t('ln_sortHigh') }}</option><option value="comprehension-low">{{ t('ln_sortLow') }}</option></select>
      <select v-model="tag"><option value="">{{ t('allTags') }}</option><option v-for="g in tags" :key="g.name" :value="g.name">{{ g.name }} ({{ g.count }})</option></select>
      <Button variant="primary" icon="plus" :pressed="showAdd" @click="showAdd = !showAdd">{{ t('addVideo') }}</Button>
    </div>

    <div v-if="showAdd || !videos.length && !loading" class="add-box">
      <form class="row" @submit.prevent="submit">
        <input v-model="url" class="grow" dir="ltr" :placeholder="t('pasteUrl')" data-testid="url-input" required />
        <Button variant="primary" type="submit" icon="download" :disabled="!url.trim()">{{ t('download') }}</Button>
      </form>
      <form class="row" @submit.prevent="importPath">
        <input v-model="path" class="grow" dir="ltr" :placeholder="t('localPath')" />
        <Button type="submit" icon="folder" :disabled="!path.trim()">{{ t('importFile') }}</Button>
        <input type="file" accept="video/*,.mkv" @change="upload" />
      </form>
    </div>

    <div v-if="loading" class="rail" aria-busy="true"><div v-for="i in 6" :key="i" class="skel-card"><div class="skel" /><div class="skel line" /></div></div>
    <EmptyState v-else-if="!videos.length && !filtering" :title="t('emptyTitle')" :hint="t('empty')" />
    <EmptyState v-else-if="!videos.length" :title="t('noResults')" />

    <template v-else>
      <ContinueShelf v-if="!filtering" />
      <Shelf v-if="lists.length && !filtering" :title="t('playlists')" to="/playlists">
        <router-link v-for="p in lists" :key="p.id" :to="`/playlists/${p.id}`" class="list-chip"><strong>{{ p.name }}</strong><span class="muted">{{ p.count }}</span></router-link>
      </Shelf>
      <Shelf v-for="s in shelves" :key="s.key" :title="s.title"><VideoCard v-for="v in s.videos" :key="v.id" :video="v" /></Shelf>
      <section class="shelf">
        <header><h2>{{ filtering ? t('results') : t('allVideos') }}</h2></header>
        <div class="grid"><VideoCard v-for="v in sorted" :key="v.id" :video="v" /></div>
      </section>
    </template>
  </div>
</template>
