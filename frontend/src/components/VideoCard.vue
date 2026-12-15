<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import { formatTime } from '../lib/cues'
import { resumePercent } from '../lib/playerLogic'
import { useJob } from '../stores'
import Icon from './Icon.vue'
import ProgressRing from './ProgressRing.vue'
import { comprehension } from '../learningStore'
import VideoMenu from './VideoMenu.vue'
import type { Video } from '../types'

const props = defineProps<{ video: Video; playlistId?: number; index?: number; selecting?: boolean; picked?: boolean }>()
const emit = defineEmits<{ pick: [id: number] }>()
const dl = useJob(() => props.video.id, 'download')
const resume = computed(() => resumePercent(props.video.position, props.video.duration))
</script>

<template>
  <div class="vcard" :class="{ selecting, picked }">
  <button v-if="selecting" type="button" class="vcard-pick" role="checkbox" :aria-checked="!!picked" :aria-label="`${t('ui_pick')}: ${video.title}`" data-testid="pick" @click="emit('pick', video.id)"><Icon v-if="picked" name="check" :size="14" /></button>
  <router-link class="poster-card" :to="{ path: `/watch/${video.id}`, query: playlistId ? { pl: playlistId } : {} }" :aria-label="video.title" @click="selecting && ($event.preventDefault(), emit('pick', video.id))">
    <span class="poster" :class="{ nothumb: !video.has_thumb }" :style="video.has_thumb ? { backgroundImage: `url(/api/videos/${video.id}/thumb)` } : {}">
      <span class="play-glyph" aria-hidden="true"><span><Icon name="play" :size="22" /></span></span>
      <span v-if="video.duration" class="dur">{{ formatTime(video.duration) }}</span>
      <span v-if="dl.state === 'running' || dl.state === 'queued'" class="ring-over"><ProgressRing :progress="dl" :size="52" /></span>
      <span v-else-if="!video.playable" class="badge-pending">{{ t('pending') }}</span>
      <span v-if="comprehension[video.id] != null" class="comp-badge" :title="t('ln_comprehension')" data-testid="comp-badge">{{ comprehension[video.id] }}%</span>
      <span v-if="video.no_sync || video.private" class="share-badge" data-testid="share-badge">{{ video.no_sync ? t('hub_badgeNoSync') : t('hub_badgePrivate') }}</span>
      <span v-if="video.watched_at" class="watched-badge" :title="t('ln_watched')" data-testid="watched-badge"><Icon name="check" :size="14" /></span>
      <span v-if="resume" class="resume"><i :style="{ width: resume + '%' }" /></span>
    </span>
    <span class="meta">
      <span class="title">{{ video.title }}</span>
      <span class="chips">
        <span v-for="s in video.subtitles" :key="s.lang" class="chip" :class="s.kind">{{ s.lang.toUpperCase() }}</span>
        <span v-for="c in video.categories.slice(0, 2)" :key="c" class="chip plain">{{ c }}</span>
      </span>
    </span>
  </router-link>
  <span class="vcard-menu"><VideoMenu :video="video" /></span>
  </div>
</template>
