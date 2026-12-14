<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { onJobFinished } from '../stores'
import { toastError } from '../toasts'
import type { GlossaryTerm, TranslationInfo } from '../types'

/** Per-video glossary editor and how the Persian track was made (mode, model, tokens, cost, Google fallbacks). */
const props = defineProps<{ videoId: number; hasFa: boolean }>()
const MAX_TERMS = 60

const terms = ref<GlossaryTerm[]>([])
const edited = ref(false)
const info = ref<TranslationInfo | null>(null)
const open = ref(false)
const saved = ref(false)
const busy = ref(false)
const dirty = ref(false)
let seq = 0  // a late response for an older video or load never overwrites newer state
let alive = true
const stopListening = onJobFinished(() => { if (!dirty.value) void load() })  // a finished translation changes the info and maybe the glossary
onBeforeUnmount(() => { alive = false; stopListening() })

async function load() {
  const my = ++seq
  try {
    const [g, i] = await Promise.all([api.glossary(props.videoId), props.hasFa ? api.translationInfo(props.videoId, 'fa') : Promise.resolve({ info: null })])
    if (!alive || my !== seq) return
    terms.value = g.terms; edited.value = g.edited; info.value = i.info; dirty.value = false
  } catch { if (alive && my === seq) toastError(t('glossaryLoadFail')) }
}
watch(() => [props.videoId, props.hasFa], load, { immediate: true })

const changed = () => { dirty.value = true; saved.value = false }
const add = () => { if (terms.value.length < MAX_TERMS) { terms.value.push({ en: '', fa: '', keep: false }); changed() } }
const remove = (i: number) => { terms.value.splice(i, 1); changed() }

async function save() {
  if (busy.value) return  // double submit
  busy.value = true
  const my = ++seq
  try {
    const clean = terms.value.filter(x => x.en.trim()).map(x => ({ en: x.en.trim(), fa: x.keep ? '' : x.fa.trim(), keep: x.keep }))
    const g = await api.saveGlossary(props.videoId, clean)
    if (!alive || my !== seq) return
    terms.value = g.terms; edited.value = g.edited; dirty.value = false; saved.value = true
  } catch (e) { toastError(e) } finally { busy.value = false }
}
async function reset() {
  if (busy.value) return
  busy.value = true
  try { await api.resetGlossary(props.videoId); await load() } catch (e) { toastError(e) } finally { busy.value = false }
}

const cost = computed(() => (info.value?.cost_usd == null ? '' : `$${info.value.cost_usd.toFixed(4)}`))
const tokens = computed(() => (info.value?.input_tokens ?? 0) + (info.value?.output_tokens ?? 0))
</script>

<template>
  <section class="tr-panel" data-testid="translation-panel">
    <button type="button" class="quiet tr-toggle" :aria-expanded="open" @click="open = !open">{{ t('glossary') }} ({{ terms.length }})</button>
    <div v-if="open" class="tr-body">
      <p class="muted">{{ t('glossaryHint') }} <span v-if="edited" class="chip">{{ t('glossaryEdited') }}</span></p>
      <p v-if="!terms.length" class="muted" data-testid="glossary-empty">{{ t('glossaryEmpty') }}</p>
      <ul class="terms">
        <li v-for="(term, i) in terms" :key="i" class="row" data-testid="term">
          <input v-model="term.en" dir="ltr" :aria-label="t('glossaryEn')" :placeholder="t('glossaryEn')" maxlength="80" @input="changed" />
          <input v-model="term.fa" :disabled="term.keep" :aria-label="t('glossaryFa')" :placeholder="t('glossaryFa')" maxlength="80" @input="changed" />
          <label class="row"><input v-model="term.keep" type="checkbox" @change="changed" />{{ t('glossaryKeep') }}</label>
          <button type="button" class="quiet" :aria-label="t('glossaryDelete')" @click="remove(i)">×</button>
        </li>
      </ul>
      <div class="row">
        <button type="button" :disabled="terms.length >= MAX_TERMS" data-testid="glossary-add" @click="add">{{ t('glossaryAdd') }}</button>
        <button type="button" class="primary" :disabled="busy || !dirty" data-testid="glossary-save" @click="save">{{ t('glossarySave') }}</button>
        <button type="button" :disabled="busy || (!edited && !terms.length)" @click="reset">{{ t('glossaryReset') }}</button>
        <span v-if="saved" class="ok">{{ t('glossarySaved') }}</span>
      </div>
    </div>
    <dl v-if="hasFa" class="info" data-testid="translation-info">
      <template v-if="info">
        <dt>{{ t('trInfoMode') }}</dt><dd>{{ info.mode }}</dd>
        <template v-if="info.model"><dt>{{ t('trInfoModel') }}</dt><dd dir="ltr">{{ info.model }}</dd></template>
        <template v-if="tokens"><dt>{{ t('trInfoTokens') }}</dt><dd dir="ltr">{{ tokens }}</dd></template>
        <template v-if="cost"><dt>{{ t('trInfoCost') }}</dt><dd dir="ltr">{{ cost }}</dd></template>
        <template v-if="info.fallback_sentences?.length"><dt>{{ t('trInfoFallback') }}</dt><dd>{{ info.fallback_sentences.length }}</dd></template>
        <template v-if="info.shortened_cues"><dt>{{ t('trInfoShortened') }}</dt><dd>{{ info.shortened_cues }}</dd></template>
      </template>
      <template v-else><dt class="muted">{{ t('trInfoTitle') }}</dt><dd class="muted">{{ t('trInfoUnknown') }}</dd></template>
    </dl>
  </section>
</template>

<style scoped>
.tr-panel { margin-top: 0.75rem; }
.tr-toggle { font-weight: 600; }
.terms { list-style: none; padding: 0; margin: 0.5rem 0; display: grid; gap: 0.4rem; }
.terms input:not([type='checkbox']) { flex: 1; min-width: 0; }
.info { display: grid; grid-template-columns: auto 1fr; gap: 0.15rem 0.75rem; margin: 0.5rem 0 0; font-size: 0.85rem; }
.info dt { color: var(--muted, #888); }
.info dd { margin: 0; }
</style>
