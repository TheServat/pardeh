<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import EmptyState from '../components/EmptyState.vue'
import Flashcards from '../components/Flashcards.vue'
import { t } from '../i18n'
import { learningApi } from '../learningApi'
import type { WordCard } from '../learningTypes'
import { formatTime } from '../lib/cues'
import { notify, toastError } from '../toasts'

const items = ref<WordCard[]>([]); const total = ref(0); const due = ref(0)
const q = ref(''); const loading = ref(true)
const review = ref<WordCard[] | null>(null)
let ctl: AbortController | null = null
let seq = 0

async function load(): Promise<void> {
  ctl?.abort(); ctl = new AbortController()
  const mine = ++seq  // a late response never overwrites a newer search
  try {
    const r = await learningApi.vocabulary({ q: q.value }, ctl.signal)
    if (mine === seq) { items.value = r.items; total.value = r.total; due.value = r.due; loading.value = false }
  } catch (e) { if ((e as Error).name !== 'AbortError') { toastError(e, () => { void load() }); loading.value = false } }
}
let timer = 0
watch(q, () => { clearTimeout(timer); timer = window.setTimeout(load, 250) })
onMounted(load)
onBeforeUnmount(() => { ctl?.abort(); clearTimeout(timer) })

async function remove(w: WordCard): Promise<void> {
  try { await learningApi.deleteWord(w.id); items.value = items.value.filter((x) => x.id !== w.id); total.value--; if (w.due_at <= Date.now() / 1000) due.value-- } catch (e) { toastError(e) }
}
async function startReview(): Promise<void> {
  try { const r = await learningApi.vocabulary({ due: true, limit: 50 }); if (r.items.length) review.value = r.items; else notify('success', t('ln_nothingDue')) } catch (e) { toastError(e) }
}
function finished(n: number): void { review.value = null; notify('success', `${t('ln_reviewed')}: ${n}`); void load() }
const when = (w: WordCard) => (w.due_at <= Date.now() / 1000 ? t('ln_dueNow') : new Date(w.due_at * 1000).toLocaleDateString())
</script>

<template>
  <div class="vocab">
    <header class="row">
      <h1 class="grow">{{ t('ln_vocabulary') }} <span class="muted small">{{ total }}</span></h1>
      <button class="primary" :disabled="!due" data-testid="start-review" @click="startReview">{{ t('ln_review') }} ({{ due }})</button>
    </header>
    <Flashcards v-if="review" :cards="review" @done="finished" />
    <template v-else>
      <input v-model="q" class="search" type="search" :placeholder="t('search')" :aria-label="t('search')" />
      <p v-if="loading" class="muted" aria-busy="true">…</p>
      <EmptyState v-else-if="!items.length" :title="q ? t('noResults') : t('ln_emptyVocab')" :hint="q ? '' : t('ln_emptyVocabHint')" />
      <ul v-else class="vocab-list">
        <li v-for="w in items" :key="w.id" data-testid="word-row">
          <div class="vw"><strong dir="ltr">{{ w.word }}</strong><span class="meaning" dir="rtl">{{ w.meaning }}</span></div>
          <p v-if="w.sentence" class="muted small" dir="ltr">{{ w.sentence }}</p>
          <p v-if="w.sentence_fa" class="muted small" dir="rtl">{{ w.sentence_fa }}</p>
          <div class="row small">
            <router-link v-if="w.video_id" :to="{ path: `/watch/${w.video_id}`, query: { t: String(Math.floor(w.at)) } }">▶ {{ w.video_title }} · {{ formatTime(w.at) }}</router-link>
            <span class="grow" /><span class="muted">{{ when(w) }}</span>
            <button class="quiet danger-q" :aria-label="t('delete')" @click="remove(w)">{{ t('delete') }}</button>
          </div>
        </li>
      </ul>
    </template>
  </div>
</template>
