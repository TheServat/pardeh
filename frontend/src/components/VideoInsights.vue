<script setup lang="ts">
import { ref } from 'vue'
import { t } from '../i18n'
import ChapterList from './ChapterList.vue'
import SummaryPanel from './SummaryPanel.vue'

defineProps<{ videoId: number; duration?: number }>()
const tab = ref<'summary' | 'chapters'>('summary')
</script>

<template>
  <section class="card-s insights">
    <div class="row tabs" role="tablist">
      <button v-for="k in (['summary', 'chapters'] as const)" :key="k" type="button" role="tab" class="quiet tab" :class="{ on: tab === k }" :aria-selected="tab === k" @click="tab = k">{{ t(k) }}</button>
    </div>
    <SummaryPanel v-if="tab === 'summary'" :video-id="videoId" />
    <ChapterList v-else :video-id="videoId" />
  </section>
</template>

<style scoped>
.insights { grid-column: 1 / -1; }
.tab.on { color: var(--indigo); box-shadow: inset 0 -2px 0 var(--indigo); border-radius: 0; }
</style>
