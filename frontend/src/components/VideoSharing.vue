<script setup lang="ts">
import { ref, watch } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { toastError } from '../toasts'
import type { Video } from '../types'

/** Per-video Hub switches: keep out of the community (private) and do not sync at all. Absolute values, so a repeat is harmless. */
const props = defineProps<{ video: Pick<Video, 'id' | 'private' | 'no_sync'> }>()
const emit = defineEmits<{ changed: [v: Video] }>()
const priv = ref(!!props.video.private)
const noSync = ref(!!props.video.no_sync)
const busy = ref(false)
watch(() => [props.video.id, props.video.private, props.video.no_sync], () => { priv.value = !!props.video.private; noSync.value = !!props.video.no_sync })

async function save(patch: { private?: boolean; no_sync?: boolean }): Promise<void> {
  if (busy.value) { priv.value = !!props.video.private; noSync.value = !!props.video.no_sync; return }  // one change at a time; undo the extra click
  busy.value = true
  try { emit('changed', await api.patchVideo(props.video.id, patch)) } catch (e) {
    priv.value = !!props.video.private; noSync.value = !!props.video.no_sync  // roll the switch back to what the server has
    toastError(e)
  } finally { busy.value = false }
}
</script>

<template>
  <section class="card-s sharing" data-testid="video-sharing" :aria-labelledby="'vs-h' + video.id">
    <h2 :id="'vs-h' + video.id">{{ t('hub_videoTitle') }}</h2>
    <p class="muted small">{{ t('hub_videoPrivacy') }}</p>
    <label class="sw"><span><b>{{ t('hub_videoPrivate') }}</b><small>{{ t('hub_videoPrivateHint') }}</small></span>
      <input v-model="priv" type="checkbox" class="switch" :disabled="busy" data-testid="sw-private" @change="save({ private: priv })" /></label>
    <label class="sw"><span><b>{{ t('hub_videoNoSync') }}</b><small>{{ t('hub_videoNoSyncHint') }}</small></span>
      <input v-model="noSync" type="checkbox" class="switch" :disabled="busy" data-testid="sw-nosync" @change="save({ no_sync: noSync })" /></label>
  </section>
</template>

<style scoped>
.sharing { padding: 1rem; display: grid; gap: .4rem; }
.sharing h2 { margin: 0; font-size: 1.05rem; }
</style>
