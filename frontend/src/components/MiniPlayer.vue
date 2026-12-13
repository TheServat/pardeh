<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { learningApiSavePosition } from '../miniApi'
import { t } from '../i18n'
import { closeMini, mini } from '../miniplayer'
import Button from './Button.vue'

const router = useRouter()
const video = ref<HTMLVideoElement>()
let lastSaved = 0

function onLoaded(): void {
  const v = video.value!
  if (mini.value && mini.value.position > 1 && mini.value.position < v.duration - 2) v.currentTime = mini.value.position
  void v.play().catch(() => undefined)
}
function save(): void {
  if (video.value && mini.value) void learningApiSavePosition(mini.value.id, video.value.currentTime)
}
function onTime(): void {
  if (video.value && Math.abs(video.value.currentTime - lastSaved) >= 5) { lastSaved = video.value.currentTime; save() }
}
async function expand(): Promise<void> {
  const m = mini.value
  if (!m) return
  save()
  closeMini()
  await router.push(`/watch/${m.id}`)
}
function close(): void { save(); closeMini() }
onMounted(() => window.addEventListener('pagehide', save))
onBeforeUnmount(() => window.removeEventListener('pagehide', save))
</script>

<template>
  <div v-if="mini" class="mini" data-testid="mini-player">
    <video ref="video" :src="mini.src" :poster="mini.poster" controls playsinline @loadedmetadata="onLoaded" @timeupdate="onTime" @ended="close" />
    <div class="mini-bar">
      <span class="grow mini-title">{{ mini.title }}</span>
      <Button variant="ghost" size="sm" round icon="fullscreen" :label="t('ln_expand')" @click="expand" />
      <Button variant="ghost" size="sm" round icon="close" :label="t('cancel')" @click="close" />
    </div>
  </div>
</template>
