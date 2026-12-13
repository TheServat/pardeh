<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { learningApi } from '../learningApi'
import { t } from '../i18n'
import type { Video } from '../types'
import { videosChanged } from '../videoActions'
import Shelf from './Shelf.vue'
import VideoCard from './VideoCard.vue'

const items = ref<Video[]>([])
let ctl: AbortController | null = null
async function load(): Promise<void> {
  ctl?.abort(); ctl = new AbortController()
  try { items.value = await learningApi.continueWatching(ctl.signal) } catch { /* the shelf is optional */ }
}
onMounted(load)
watch(videosChanged, load)
onBeforeUnmount(() => ctl?.abort())
</script>

<template>
  <Shelf v-if="items.length" :title="t('continueWatching')" data-testid="continue-shelf">
    <VideoCard v-for="v in items" :key="v.id" :video="v" />
  </Shelf>
</template>
