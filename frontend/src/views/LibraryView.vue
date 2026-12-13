<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import VideoCard from '../components/VideoCard.vue'
import { t } from '../i18n'
import { onJobFinished } from '../stores'
import type { NameCount, Video } from '../types'

const videos = ref<Video[]>([])
const cats = ref<NameCount[]>([])
const tags = ref<NameCount[]>([])
const q = ref(''); const category = ref(''); const tag = ref('')
const url = ref(''); const path = ref(''); const msg = ref(''); const err = ref('')
let ctl: AbortController | null = null
let seq = 0

async function load(): Promise<void> {
  ctl?.abort()                       // a newer query supersedes the older one
  ctl = new AbortController()
  const mine = ++seq
  try {
    const r = await api.videos({ q: q.value, category: category.value, tag: tag.value }, ctl.signal)
    if (mine === seq) videos.value = r  // never let a late response overwrite newer state
  } catch (e) { if ((e as Error).name !== 'AbortError') err.value = (e as Error).message }
}
async function loadFacets(): Promise<void> { [cats.value, tags.value] = await Promise.all([api.categories(), api.tags()]) }

let timer: number | undefined
watch([q, category, tag], () => { clearTimeout(timer); timer = window.setTimeout(load, 250) })
const off = onJobFinished(() => { void load(); void loadFacets() })
onMounted(() => { void load(); void loadFacets() })
onBeforeUnmount(() => { off(); ctl?.abort(); clearTimeout(timer) })

async function submit(): Promise<void> {
  err.value = ''; msg.value = ''
  try { await api.download(url.value); url.value = ''; msg.value = '✓' } catch (e) { err.value = (e as Error).message }
}
async function importPath(): Promise<void> {
  err.value = ''
  try { await api.importPath(path.value); path.value = ''; await load() } catch (e) { err.value = (e as Error).message }
}
async function upload(e: Event): Promise<void> {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  try { await api.upload(f); await load() } catch (x) { err.value = (x as Error).message }
}
</script>

<template>
  <form class="row panel" @submit.prevent="submit">
    <input v-model="url" class="grow" dir="ltr" :placeholder="t('pasteUrl')" data-testid="url-input" required />
    <button class="primary" :disabled="!url.trim()">{{ t('download') }}</button>
  </form>
  <form class="row" style="margin-bottom:.8rem" @submit.prevent="importPath">
    <input v-model="path" class="grow" dir="ltr" :placeholder="t('localPath')" />
    <button :disabled="!path.trim()">{{ t('importFile') }}</button>
    <input type="file" accept="video/*,.mkv" @change="upload" />
  </form>
  <p v-if="err" class="error">{{ err }}</p>
  <div class="row">
    <input v-model="q" class="grow" :placeholder="t('search')" />
    <select v-model="category"><option value="">{{ t('allCategories') }}</option><option v-for="c in cats" :key="c.name" :value="c.name">{{ c.name }} ({{ c.count }})</option></select>
    <select v-model="tag"><option value="">{{ t('allTags') }}</option><option v-for="g in tags" :key="g.name" :value="g.name">{{ g.name }} ({{ g.count }})</option></select>
  </div>
  <p v-if="!videos.length" class="muted">{{ t('empty') }}</p>
  <div class="grid"><VideoCard v-for="v in videos" :key="v.id" :video="v" /></div>
</template>
