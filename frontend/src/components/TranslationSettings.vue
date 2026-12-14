<script setup lang="ts">
import { computed } from 'vue'
import { t } from '../i18n'
import type { Settings, TranslationMode } from '../types'

/** Translation mode and its options (edits the settings object; the Settings form saves it). */
const props = defineProps<{ s: Settings }>()
const MODES: TranslationMode[] = ['auto', 'google', 'google+llm-fix', 'llm', 'local']
const llmMode = computed(() => ['llm', 'google+llm-fix'].includes(props.s.translation_mode))
</script>

<template>
  <div class="panel form" data-testid="translation-settings">
    <h2 style="grid-column:1/-1">{{ t('trTitle') }}</h2>
    <label for="tr-mode">{{ t('trMode') }}</label>
    <span>
      <select id="tr-mode" v-model="s.translation_mode" data-testid="tr-mode">
        <option v-for="m in MODES" :key="m" :value="m">{{ t('mode_' + m) }}</option>
      </select>
      <small class="muted block" data-testid="tr-hint">{{ t('hint_' + s.translation_mode) }}</small>
    </span>
    <template v-if="s.translation_mode === 'llm'">
      <label for="tr-batch">{{ t('trBatch') }}</label><input id="tr-batch" v-model.number="s.translate_sentence_batch" type="number" min="5" max="100" />
      <label for="tr-glossary">{{ t('trGlossary') }}</label><span><input id="tr-glossary" v-model="s.translate_glossary" type="checkbox" /></span>
    </template>
    <template v-if="llmMode">
      <label for="tr-shorten">{{ t('trShorten') }}</label><span><input id="tr-shorten" v-model="s.shorten_long_cues" type="checkbox" /></span>
      <label for="tr-cps">{{ t('trMaxCps') }}</label><input id="tr-cps" v-model.number="s.max_cps" type="number" min="8" max="30" step="1" />
    </template>
    <label for="tr-digits">{{ t('trDigits') }}</label>
    <select id="tr-digits" v-model="s.persian_digits">
      <option value="keep">{{ t('digits_keep') }}</option><option value="persian">{{ t('digits_persian') }}</option><option value="latin">{{ t('digits_latin') }}</option>
    </select>
  </div>
</template>

<style scoped>
.block { display: block; margin-top: 0.25rem; }
</style>
