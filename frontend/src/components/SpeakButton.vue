<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { t } from '../i18n'
import { speech } from '../lib/speech'
import { speakable } from '../lib/tts'
import Button from './Button.vue'

/**
 * Speaks an English word or line with the system voice. Pressing it again while it speaks stops it; starting another
 * one cancels this one. Without an English voice it stays visible but disabled, with a tooltip that says why.
 */
const props = defineProps<{ text: string | null | undefined; size?: 'sm' | 'md' }>()
const key = Math.random().toString(36).slice(2)
const line = computed(() => speakable(props.text))
const missing = computed(() => speech.ready.value && !speech.available.value)
const speaking = computed(() => speech.speakingKey.value === key)
const label = computed(() => {
  const what = (line.value ?? '').slice(0, 60)
  return speaking.value ? t('tts_stop') : `${t('tts_speak')}: ${what}`
})
onMounted(() => { void speech.load() })
</script>

<template>
  <span class="speak" :title="missing ? t('tts_unavailable') : undefined">
    <Button variant="ghost" :size="size ?? 'sm'" round icon="volume" :label="missing ? t('tts_unavailable') : label" :pressed="speaking" :disabled="missing || !line"
      data-testid="speak" @click.stop="speech.speak(line, key)" />
  </span>
</template>

<style scoped>
.speak { display: inline-flex; vertical-align: middle; }
</style>
