<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import EmptyState from '../components/EmptyState.vue'
import { t } from '../i18n'
import { formatTime } from '../lib/cues'
import { humanDuration, totalDuration } from '../lib/shelves'
import Button from '../components/Button.vue'
import Menu from '../components/Menu.vue'
import ProgressButton from '../components/ProgressButton.vue'
import type { MenuItem } from '../lib/menu'
import { engineRecoveries } from '../lib/connection'
import { onJobFinished, useJobs } from '../stores'
import { guard, quietError, toastError } from '../toasts'
import type { PlaylistDetail } from '../types'

const props = defineProps<{ pid?: string }>()
const all = ref<PlaylistDetail[]>([])
const name = ref('')
const router = useRouter()
const loading = ref(true)

async function load(): Promise<void> {
  const lists = await api.playlists()
  all.value = await Promise.all(lists.map((l) => api.playlist(l.id)))
  loading.value = false
}
const detail = computed(() => (props.pid ? all.value.find((p) => p.id === Number(props.pid)) : undefined))
const off = onJobFinished(() => { void load() })
watch(engineRecoveries, () => { void load().catch((e) => { quietError(e) }) })
onMounted(() => { void load().catch((e) => { quietError(e); loading.value = false }) })
onBeforeUnmount(off)

const run = (fn: () => Promise<unknown>) => guard(fn)
const create = () => run(async () => { await api.createPlaylist(name.value); name.value = ''; await load() })
const remove = (id: number) => run(async () => { await api.deletePlaylist(id); await load() })  // the menu already asked for confirmation
const listItems = (p: PlaylistDetail): MenuItem[] => [
  { id: 'open', label: t('menu_open'), icon: 'folder' },
  { id: 'play', label: t('menu_playAll'), icon: 'play', disabled: !p.videos.some((v) => v.playable) },
  { id: 'delete', label: t('menu_deleteList'), icon: 'delete', danger: true, confirm: true, separatorBefore: true },
]
function onList(p: PlaylistDetail, id: string): void {
  const v = p.videos.find((x) => x.playable)
  if (id === 'open') void router.push(`/playlists/${p.id}`)
  else if (id === 'play' && v) void router.push({ path: `/watch/${v.id}`, query: { pl: p.id } })
  else if (id === 'delete') void remove(p.id)
}
const trackItems = (): MenuItem[] => [
  { id: 'open', label: t('menu_openVideo'), icon: 'play' },
  { id: 'remove', label: t('menu_removeFromList'), icon: 'minus', danger: true, confirm: true, confirmLabel: t('menu_removeConfirm'), separatorBefore: true },
]
function onTrack(listId: number, videoId: number, id: string): void {
  if (id === 'open') void router.push({ path: `/watch/${videoId}`, query: { pl: listId } })
  else if (id === 'remove') void run(async () => { await api.removeFromPlaylist(listId, videoId); await load() })
}
const covers = (p: PlaylistDetail) => p.videos.filter((v) => v.has_thumb).slice(0, 4)
const ids = () => detail.value?.videos.map((v) => v.id) ?? []
const dlAgg = useJobs(ids, 'download'); const genAgg = useJobs(ids, 'transcribe'); const trAgg = useJobs(ids, 'translate')
const first = computed(() => detail.value?.videos.find((v) => v.playable))
</script>

<template>
  <template v-if="!pid">
    <div class="page-head"><h1>{{ t('playlists') }}</h1>
      <form class="row" @submit.prevent="create"><input v-model="name" :placeholder="t('newPlaylist')" required maxlength="200" /><Button variant="primary" type="submit" icon="plus">{{ t('save') }}</Button></form>
    </div>
    <div v-if="loading" class="grid"><div v-for="i in 4" :key="i" class="skel-card"><div class="skel" /><div class="skel line" /></div></div>
    <EmptyState v-else-if="!all.length" :title="t('noPlaylists')" :hint="t('noPlaylistsHint')" />
    <div v-else class="grid">
      <div v-for="p in all" :key="p.id" class="vcard">
        <router-link :to="`/playlists/${p.id}`" class="poster-card">
          <span class="mosaic" :class="['n' + covers(p).length, { nothumb: !covers(p).length }]"><i v-for="v in covers(p)" :key="v.id" :style="{ backgroundImage: `url(/api/videos/${v.id}/thumb)` }" /></span>
          <span class="meta"><span class="title">{{ p.name }}</span><span class="muted">{{ p.videos.length }} · {{ humanDuration(totalDuration(p.videos), t('h'), t('min')) }}</span></span>
        </router-link>
        <span class="vcard-menu"><Menu :items="listItems(p)" :label="t('menu_more')" size="sm" @select="onList(p, $event)" /></span>
      </div>
    </div>
  </template>

  <template v-else-if="detail">
    <section class="album">
      <span class="mosaic big" :class="['n' + covers(detail).length, { nothumb: !covers(detail).length }]"><i v-for="v in covers(detail)" :key="v.id" :style="{ backgroundImage: `url(/api/videos/${v.id}/thumb)` }" /></span>
      <div class="album-info">
        <router-link to="/playlists" class="muted">{{ t('playlists') }}</router-link>
        <h1>{{ detail.name }}</h1>
        <p class="muted">{{ detail.videos.length }} {{ t('videos') }} · {{ humanDuration(totalDuration(detail.videos), t('h'), t('min')) }}</p>
        <div class="row">
          <Button v-if="first" variant="primary" icon="play" :to="{ path: `/watch/${first.id}`, query: { pl: detail.id } }">{{ t('playAll') }}</Button>
          <ProgressButton v-if="dlAgg.total" :label="t('downloading')" :progress="dlAgg" readonly />
          <ProgressButton :label="t('generateAll')" icon="subtitles" :progress="genAgg" @start="run(() => api.generatePlaylist(detail!.id))" />
          <ProgressButton :label="t('translateAll')" icon="translate" :progress="trAgg" primary @start="run(() => api.translatePlaylist(detail!.id))" />
          <Menu :items="listItems(detail!).filter((i) => i.id !== 'open')" :label="t('menu_more')" @select="onList(detail!, $event); $event === 'delete' && $router.push('/playlists')" />
        </div>
      </div>
    </section>
    <ol class="tracklist">
      <li v-for="(v, i) in detail.videos" :key="v.id">
        <router-link :to="{ path: `/watch/${v.id}`, query: { pl: detail.id } }" class="track">
          <span class="num">{{ i + 1 }}</span>
          <span class="thumb-s" :class="{ nothumb: !v.has_thumb }" :style="v.has_thumb ? { backgroundImage: `url(/api/videos/${v.id}/thumb)` } : {}" />
          <span class="t-title">{{ v.title }}</span>
          <span class="chips"><span v-for="s in v.subtitles" :key="s.lang" class="chip" :class="s.kind">{{ s.lang.toUpperCase() }}</span></span>
          <span class="t-dur">{{ v.duration ? formatTime(v.duration) : '' }}</span>
        </router-link>
        <span class="row-menu"><Menu :items="trackItems()" :label="t('menu_more')" size="sm" @select="onTrack(detail!.id, v.id, $event)" /></span>
      </li>
    </ol>
  </template>
  <EmptyState v-else-if="!loading" :title="t('notFound')" />
</template>
