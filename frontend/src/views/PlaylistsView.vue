<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import VideoCard from '../components/VideoCard.vue'
import { t } from '../i18n'
import { onJobFinished } from '../stores'
import type { Playlist, PlaylistDetail } from '../types'

const props = defineProps<{ pid?: string }>()
const lists = ref<Playlist[]>([])
const detail = ref<PlaylistDetail | null>(null)
const name = ref('')
const err = ref('')

async function load(): Promise<void> {
  lists.value = await api.playlists()
  detail.value = props.pid ? await api.playlist(Number(props.pid)) : null
}
const off = onJobFinished(() => { void load() })
onMounted(() => { void load().catch((e) => { err.value = e.message }) })
onBeforeUnmount(off)

async function create(): Promise<void> { await api.createPlaylist(name.value); name.value = ''; await load() }
async function remove(id: number): Promise<void> { if (confirm(t('deleteConfirm'))) { await api.deletePlaylist(id); await load() } }
const run = async (fn: () => Promise<unknown>) => { try { await fn() } catch (e) { err.value = (e as Error).message } }
</script>

<template>
  <p v-if="err" class="error">{{ err }}</p>
  <template v-if="!detail">
    <form class="row panel" @submit.prevent="create">
      <input v-model="name" class="grow" :placeholder="t('newPlaylist')" required maxlength="200" />
      <button class="primary">{{ t('save') }}</button>
    </form>
    <div v-for="p in lists" :key="p.id" class="panel row">
      <router-link :to="`/playlists/${p.id}`" class="grow"><strong>{{ p.name }}</strong> <span class="muted">({{ p.count }})</span></router-link>
      <button class="danger" @click="remove(p.id)">{{ t('delete') }}</button>
    </div>
  </template>
  <template v-else>
    <div class="row">
      <router-link to="/playlists">←</router-link>
      <h2 class="grow" style="margin:0">{{ detail.name }}</h2>
      <button @click="run(() => api.generatePlaylist(detail!.id))">{{ t('generateAll') }}</button>
      <button @click="run(() => api.translatePlaylist(detail!.id))">{{ t('translateAll') }}</button>
    </div>
    <div class="grid"><VideoCard v-for="v in detail.videos" :key="v.id" :video="v" :playlist-id="detail.id" /></div>
  </template>
</template>
