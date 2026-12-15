<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { learningApi } from '../learningApi'
import { t } from '../i18n'
import type { WordCard } from '../learningTypes'
import { toastError } from '../toasts'
import { registerLineSource } from '../lib/speakTarget'
import Button from './Button.vue'
import SpeakButton from './SpeakButton.vue'

const props = defineProps<{ cards: WordCard[] }>()
const emit = defineEmits<{ done: [answered: number] }>()
const queue = ref<WordCard[]>([...props.cards])
const shown = ref(false)
const busy = ref(false)
const answered = ref(0)
const card = computed(() => queue.value[0])
const buttons = [[0, 'ln_again'], [1, 'ln_hard'], [2, 'ln_good'], [3, 'ln_easy']] as const

async function answer(q: number): Promise<void> {
  const c = card.value
  if (!c || busy.value || !shown.value) return  // busy: a double click never sends two answers
  busy.value = true
  try {
    const r = await learningApi.review(c.id, q, c.reps)
    answered.value++
    queue.value.shift()
    // A lapse comes back at the end of this session; `applied: false` means another tab already answered it.
    if (r.applied && q === 0) queue.value.push(r.card)
    shown.value = false
    if (!queue.value.length) emit('done', answered.value)
  } catch (e) { toastError(e) } finally { busy.value = false }
}
function onKey(e: KeyboardEvent): void {
  if ((e.target as HTMLElement).tagName === 'INPUT') return
  if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); shown.value = true }
  else if (['1', '2', '3', '4'].includes(e.key)) void answer(Number(e.key) - 1)
}
let unregister = (): void => undefined
onMounted(() => { window.addEventListener('keydown', onKey); unregister = registerLineSource(() => card.value?.word ?? null) })  // the S shortcut says the card's word
onBeforeUnmount(() => { window.removeEventListener('keydown', onKey); unregister() })
</script>

<template>
  <div v-if="card" class="flash" data-testid="flashcard">
    <p class="muted small">{{ queue.length }} {{ t('ln_left') }}</p>
    <div class="flash-card">
      <strong class="flash-word" dir="ltr">{{ card.word }}</strong> <SpeakButton :text="card.word" size="md" />
      <p class="muted" dir="ltr">{{ card.sentence }} <SpeakButton v-if="card.sentence" :text="card.sentence" /></p>
      <template v-if="shown">
        <p class="meaning" dir="rtl" data-testid="flash-meaning">{{ card.meaning }}</p>
        <p v-if="card.sentence_fa" class="muted small" dir="rtl">{{ card.sentence_fa }}</p>
      </template>
    </div>
    <Button v-if="!shown" variant="primary" icon="sparkle" @click="shown = true">{{ t('ln_show') }} <kbd>Space</kbd></Button>
    <div v-else class="row flash-answers">
      <Button v-for="[q, key] in buttons" :key="q" :variant="q === 0 ? 'danger' : q === 2 ? 'primary' : 'secondary'" :disabled="busy" :data-testid="'answer-' + q" @click="answer(q)">{{ t(key) }} <kbd>{{ q + 1 }}</kbd></Button>
    </div>
  </div>
</template>
