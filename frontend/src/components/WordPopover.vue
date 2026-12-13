<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { t } from '../i18n'
import type { WordPick } from '../learningTypes'

const props = defineProps<{ pick: WordPick; state: 'loading' | 'ready' | 'error'; meaning: string; saved: boolean; saving: boolean; error?: string }>()
const emit = defineEmits<{ save: []; close: []; retry: [] }>()

const style = computed(() => {  // keep the card inside the viewport
  const w = 300; const left = Math.min(Math.max(8, props.pick.x - w / 2), window.innerWidth - w - 8)
  const below = props.pick.y < window.innerHeight / 2
  return { left: left + 'px', top: below ? props.pick.y + 18 + 'px' : 'auto', bottom: below ? 'auto' : window.innerHeight - props.pick.y + 18 + 'px', width: w + 'px' }
})
const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); emit('close') } }
onMounted(() => window.addEventListener('keydown', onKey, true))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))
</script>

<template>
  <div class="word-pop-backdrop" @pointerdown.self="emit('close')" />
  <div class="word-pop" role="dialog" :aria-label="pick.word" :style="style" data-testid="word-popover" data-no-shortcuts>
    <header>
      <strong dir="ltr" class="word-title">{{ pick.word }}</strong>
      <span class="grow" />
      <button class="quiet" :aria-label="t('cancel')" @click="emit('close')">✕</button>
    </header>
    <p v-if="state === 'loading'" class="muted" aria-busy="true">{{ t('ln_loading') }}</p>
    <p v-else-if="state === 'error'" class="error">{{ error || t('ln_lookupFailed') }} <button class="quiet" @click="emit('retry')">{{ t('retry') }}</button></p>
    <p v-else class="meaning" dir="rtl" data-testid="meaning">{{ meaning }}</p>
    <p class="muted small ctx" dir="ltr">{{ pick.sentence }}</p>
    <footer>
      <button class="primary" :disabled="state !== 'ready' || saved || saving" data-testid="save-word" @click="emit('save')">{{ saved ? '✓ ' + t('ln_saved') : t('ln_saveWord') }}</button>
      <router-link class="quiet" to="/vocabulary">{{ t('ln_vocabulary') }}</router-link>
    </footer>
  </div>
</template>
