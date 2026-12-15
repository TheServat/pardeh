<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { formatBytes } from '../lib/cues'
import { initialRevision, missingLocally, modelLabel, pickerLangs, sortRevisions, starsLabel } from '../lib/hub'
import type { CommunityInfo, CommunityLang } from '../types'
import Button from './Button.vue'
import Icon from './Icon.vue'

/**
 * "Subtitles from the community" for a YouTube video. Shown only when the Hub has revisions; opens by itself when a
 * language is missing locally, otherwise behind a button. Applying replaces that language's local track, so it is
 * always an explicit click. Answers for an older video id are dropped (AbortController plus a sequence check).
 */
const props = defineProps<{ videoId: number; refreshKey?: number }>()
const emit = defineEmits<{ applied: [lang: CommunityLang] }>()

const info = ref<CommunityInfo | null>(null)
const open = ref(false)
const choice = ref<Partial<Record<CommunityLang, number | null>>>({})
const busy = ref<CommunityLang | null>(null)
const error = ref('')
const done = ref('')
let ctl: AbortController | null = null
let seq = 0

async function load(): Promise<void> {
  ctl?.abort(); ctl = new AbortController()
  const mine = ++seq
  try {
    const r = await api.community(props.videoId, ctl.signal)
    if (mine !== seq) return
    info.value = r
    choice.value = Object.fromEntries(pickerLangs(r).map((l) => [l, initialRevision(r.tracks[l]!)]))  // default = highest rated
    open.value = missingLocally(r)
  } catch (e) {
    if ((e as Error).name !== 'AbortError' && mine === seq) info.value = null  // a lookup failure just hides the picker
  }
}
watch(() => [props.videoId, props.refreshKey], () => { error.value = ''; done.value = ''; void load() }, { immediate: true })
let alive = true
onBeforeUnmount(() => { alive = false; seq++; ctl?.abort() })

const langs = computed(() => (info.value?.available ? pickerLangs(info.value) : []))
async function use(lang: CommunityLang): Promise<void> {
  const id = choice.value[lang]
  if (busy.value || id == null) return  // single flight: one apply at a time
  const vid = props.videoId
  const stale = (): boolean => !alive || props.videoId !== vid  // the page moved to another video (or closed) while applying
  busy.value = lang; error.value = ''; done.value = ''
  try {
    await api.applyCommunity(vid, lang, id)
    if (stale()) return  // applied server-side, but this card no longer shows that video: say nothing about it
    done.value = t('hub_comApplied'); emit('applied', lang)
    await load()
  } catch { if (!stale()) error.value = t('hub_comFailed') } finally { if (alive) busy.value = null }
}
</script>

<template>
  <section v-if="langs.length" class="community" data-testid="community" :aria-labelledby="'com-h' + videoId">
    <div class="head">
      <h2 :id="'com-h' + videoId"><Icon name="subtitles" :size="17" />{{ t('hub_comTitle') }}</h2>
      <span v-if="!open && info && missingLocally(info)" class="chip hot" data-testid="com-missing">{{ t('hub_comMissing') }}</span>
      <Button v-if="!open || !info || !missingLocally(info)" variant="ghost" size="sm" :aria-expanded="open" data-testid="com-toggle" @click="open = !open">
        {{ open ? t('hub_comClose') : t('hub_comOpen') }}
      </Button>
    </div>
    <div v-if="open" class="langs">
      <p class="muted small">{{ t('hub_comHint') }}</p>
      <fieldset v-for="lang in langs" :key="lang" class="lang" :data-testid="'com-' + lang">
        <legend>{{ t('hub_comLang_' + lang) }}<span v-if="info!.tracks[lang]!.has_local" class="muted small"> · {{ t('hub_comLocal') }}</span></legend>
        <label v-for="r in sortRevisions(info!.tracks[lang]!.revisions)" :key="r.id" class="rev" :class="{ on: choice[lang] === r.id }">
          <input v-model="choice[lang]" type="radio" :name="'com-' + lang" :value="r.id" :data-testid="'rev-' + r.id" />
          <span class="grow">
            <b>{{ r.author || t('hub_comAnon') }}</b>
            <span v-if="r.is_default" class="chip" data-testid="badge-default">{{ t('hub_comDefault') }}</span>
            <span v-if="info!.tracks[lang]!.has_local && info!.tracks[lang]!.selected_revision_id === r.id" class="chip on" data-testid="badge-using">{{ t('hub_comUsing') }}</span>
            <small class="muted">
              ★ <span dir="ltr">{{ starsLabel(r) }}</span>
              <template v-if="modelLabel(r)"> · <span dir="ltr">{{ modelLabel(r) }}</span></template>
              · <span dir="ltr">{{ formatBytes(r.size) }}</span>
            </small>
          </span>
        </label>
        <p v-if="info!.tracks[lang]!.has_local" class="muted small">{{ t('hub_comReplace') }}</p>
        <Button variant="primary" size="sm" :loading="busy === lang" :disabled="busy !== null || choice[lang] == null" :data-testid="'use-' + lang" @click="use(lang)">{{ t('hub_comUse') }}</Button>
      </fieldset>
    </div>
    <p v-if="done" class="small" role="status" data-testid="com-done">{{ done }}</p>
    <p v-if="error" class="small error" role="alert" data-testid="com-error">{{ error }}</p>
  </section>
</template>

<style scoped>
/* A tool strip under the player: one quiet row when closed, a card when open. */
.community { flex: 1 1 100%; display: grid; gap: .7rem; padding-block: .55rem; padding-inline: 1rem .6rem; background: var(--surface); border: 1px solid var(--line-soft); border-radius: var(--r-lg); box-shadow: var(--shadow-1); }
.head { display: flex; align-items: center; gap: .6rem; min-height: 2.2rem; }
.head h2 { display: flex; align-items: center; gap: .45rem; margin: 0; font-size: var(--fs-sm); font-weight: 700; margin-inline-end: auto; }
.head h2 :deep(svg) { color: var(--amber); }
.chip.hot { background: var(--cta); color: var(--on-cta); border-color: transparent; }
.langs { display: grid; gap: 1rem; padding-block: .3rem .6rem; padding-inline-end: .4rem; }
.lang { border: 0; padding: 0; margin: 0; display: grid; gap: .5rem; justify-items: start; }
.lang legend { font-weight: 700; padding: 0; margin-bottom: .3rem; }
.rev { display: flex; gap: .6rem; align-items: flex-start; width: 100%; padding: .55rem .7rem; border: 1px solid var(--line-soft); border-radius: var(--r-md); background: var(--surface-2); cursor: pointer; transition: border-color var(--dur-1); }
.rev:hover { border-color: var(--line); }
.rev.on { border-color: var(--indigo); background: var(--indigo-soft); }
.rev .grow { display: grid; gap: .25rem; justify-items: start; }
.error { color: var(--danger); }
</style>
