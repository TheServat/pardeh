<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { t } from '../i18n'
import { runVideoAction, videoMenuItems } from '../videoActions'
import type { Playlist, Video } from '../types'
import Menu from './Menu.vue'

const props = defineProps<{ video: Video; onWatchPage?: boolean }>()
const emit = defineEmits<{ deleted: []; export: [id: string] }>()
const router = useRouter()
const playlists = ref<Playlist[]>([])
let seq = 0

async function refreshLists(): Promise<void> {  // fresh on every open; an older answer never replaces a newer one
  const mine = ++seq
  try { const l = await api.playlists(); if (mine === seq) playlists.value = l } catch { /* the sub-list just stays as it was */ }
}
const items = computed(() => videoMenuItems(props.video, playlists.value, { onWatchPage: props.onWatchPage }))
async function select(id: string): Promise<void> {
  if (id === 'mkv' || id.startsWith('sub:')) { emit('export', id); return }  // handled by the watch page (progress lives there)
  if (await runVideoAction(id, props.video, router) === 'deleted') emit('deleted')
}
onBeforeUnmount(() => { seq++ })
</script>

<template>
  <Menu :items="items" :label="t('menu_actions')" size="sm" @open="refreshLists" @select="select" />
</template>
