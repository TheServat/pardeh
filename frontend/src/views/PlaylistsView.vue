<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import EmptyState from '../components/EmptyState.vue'
import { t } from '../i18n'
import { formatTime } from '../lib/cues'
import { humanDuration, totalDuration } from '../lib/shelves'
import ProgressButton from '../components/ProgressButton.vue'
import { onJobFinished, useJobs } from '../stores'
import { guard, toastError } from '../toasts'
import type { PlaylistDetail } from '../types'

const props = defineProps<{ pid?: string }>()
const all = ref<PlaylistDetail[]>([])
const name = ref('')
const loading = ref(true)

async function load(): Promise<void> {
  const lists = await api.playlists()
  all.value = await Promise.all(lists.map((l) => api.playlist(l.id)))
  loading.value = false
}
const detail = computed(() => (props.pid ? all.value.find((p) => p.id === Number(props.pid)) : undefined))
const off = onJobFinished(() => { void load() })
onMounted(() => { void load().catch((e) => { toastError(e); loading.value = false }) })
onBeforeUnmount(off)

const run = (fn: () => Promise<unknown>) => guard(fn)
const create = () => run(async () => { await api.createPlaylist(name.value); name.value = ''; await load() })
const remove = (id: number) => run(async () => { if (confirm(t('deleteConfirm'))) { await api.deletePlaylist(id); await load() } })
const covers = (p: PlaylistDetail) => p.videos.filter((v) => v.has_thumb).slice(0, 4)
const ids = () => detail.value?.videos.map((v) => v.id) ?? []
const dlAgg = useJobs(ids, 'download'); const genAgg = useJobs(ids, 'transcribe'); const trAgg = useJobs(ids, 'translate')
const first = computed(() => detail.value?.videos.find((v) => v.playable))
</script>

<template>
  <template v-if="!pid">
    <div class="page-head"><h1>{{ t('playlists') }}</h1>
      <form class="row" @submit.prevent="create"><input v-model="name" :placeholder="t('newPlaylist')" required maxlength="200" /><button class="primary">{{ t('save') }}</button></form>
    </div>
    <div v-if="loading" class="grid"><div v-for="i in 4" :key="i" class="skel-card"><div class="skel" /><div class="skel line" /></div></div>
    <EmptyState v-else-if="!all.length" :title="t('noPlaylists')" :hint="t('noPlaylistsHint')" />
    <div v-else class="grid">
      <router-link v-for="p in all" :key="p.id" :to="`/playlists/${p.id}`" class="poster-card">
        <span class="mosaic" :class="'n' + covers(p).length"><i v-for="v in covers(p)" :key="v.id" :style="{ backgroundImage: `url(/api/videos/${v.id}/thumb)` }" /></span>
        <span class="meta"><span class="title">{{ p.name }}</span><span class="muted">{{ p.videos.length }} · {{ humanDuration(totalDuration(p.videos), t('h'), t('min')) }}</span></span>
      </router-link>
    </div>
  </template>

  <template v-else-if="detail">
    <section class="album">
      <span class="mosaic big" :class="'n' + covers(detail).length"><i v-for="v in covers(detail)" :key="v.id" :style="{ backgroundImage: `url(/api/videos/${v.id}/thumb)` }" /></span>
      <div class="album-info">
        <router-link to="/playlists" class="muted">{{ t('playlists') }}</router-link>
        <h1>{{ detail.name }}</h1>
        <p class="muted">{{ detail.videos.length }} {{ t('videos') }} · {{ humanDuration(totalDuration(detail.videos), t('h'), t('min')) }}</p>
        <div class="row">
          <router-link v-if="first" class="cta" :to="{ path: `/watch/${first.id}`, query: { pl: detail.id } }">▶ {{ t('playAll') }}</router-link>
          <ProgressButton v-if="dlAgg.total" :label="t('downloading')" :progress="dlAgg" readonly />
          <ProgressButton :label="t('generateAll')" :progress="genAgg" @start="run(() => api.generatePlaylist(detail!.id))" />
          <ProgressButton :label="t('translateAll')" :progress="trAgg" primary @start="run(() => api.translatePlaylist(detail!.id))" />
          <button class="danger" @click="remove(detail!.id).then(() => $router.push('/playlists'))">{{ t('delete') }}</button>
        </div>
      </div>
    </section>
    <ol class="tracklist">
      <li v-for="(v, i) in detail.videos" :key="v.id">
        <router-link :to="{ path: `/watch/${v.id}`, query: { pl: detail.id } }" class="track">
          <span class="num">{{ i + 1 }}</span>
          <span class="thumb-s" :style="v.has_thumb ? { backgroundImage: `url(/api/videos/${v.id}/thumb)` } : {}" />
          <span class="t-title">{{ v.title }}</span>
          <span class="chips"><span v-for="s in v.subtitles" :key="s.lang" class="chip" :class="s.kind">{{ s.lang.toUpperCase() }}</span></span>
          <span class="t-dur">{{ v.duration ? formatTime(v.duration) : '' }}</span>
        </router-link>
      </li>
    </ol>
  </template>
  <EmptyState v-else-if="!loading" :title="t('notFound')" />
</template>
