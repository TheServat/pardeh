<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { learningApi } from '../learningApi'
import { t } from '../i18n'
import type { Video } from '../types'
import Shelf from './Shelf.vue'
import VideoCard from './VideoCard.vue'

const items = ref<Video[]>([])
let ctl: AbortController | null = null
onMounted(async () => {
  ctl = new AbortController()
  try { items.value = await learningApi.continueWatching(ctl.signal) } catch { /* the shelf is optional */ }
})
onBeforeUnmount(() => ctl?.abort())
</script>

<template>
  <Shelf v-if="items.length" :title="t('continueWatching')" data-testid="continue-shelf">
    <VideoCard v-for="v in items" :key="v.id" :video="v" />
  </Shelf>
</template>
