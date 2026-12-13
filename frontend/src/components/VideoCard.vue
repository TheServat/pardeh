<script setup lang="ts">
import { formatTime } from '../lib/cues'
import { t } from '../i18n'
import type { Video } from '../types'

defineProps<{ video: Video; playlistId?: number }>()
</script>

<template>
  <article class="card">
    <router-link :to="{ path: `/watch/${video.id}`, query: playlistId ? { pl: playlistId } : {} }" class="thumb"
      :style="video.has_thumb ? { backgroundImage: `url(/api/videos/${video.id}/thumb)` } : {}">
      <span v-if="video.duration" class="dur">{{ formatTime(video.duration) }}</span>
    </router-link>
    <div class="body">
      <h3>{{ video.title }}</h3>
      <div v-if="!video.playable" class="muted">{{ t('pending') }}</div>
      <div>
        <span v-for="s in video.subtitles" :key="s.lang" class="chip" :class="[s.lang, s.kind]" :title="t('kind_' + s.kind)">
          {{ s.lang.toUpperCase() }} · {{ t('kind_' + s.kind) }}
        </span>
      </div>
      <div>
        <span v-for="c in video.categories" :key="'c' + c" class="chip">📁 {{ c }}</span>
        <span v-for="g in video.tags" :key="'t' + g" class="chip"># {{ g }}</span>
      </div>
    </div>
  </article>
</template>
