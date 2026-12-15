<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'
import EmptyState from '../components/EmptyState.vue'
import { t } from '../i18n'
import { formatTime } from '../lib/cues'
import { latest, searchable, watchLink } from '../lib/search'
import { toastError } from '../toasts'
import type { SearchResult } from '../types'

const q = ref('')
const lang = ref('')
const result = ref<SearchResult | null>(null)
const busy = ref(false)
const seq = latest()  // aborts the previous request; late responses of older queries are ignored
let timer: number | undefined

async function run(): Promise<void> {
  if (!searchable(q.value)) { seq.cancel(); result.value = null; busy.value = false; return }
  const req = seq.begin()
  busy.value = true
  try {
    const r = await api.search(q.value.trim(), lang.value, 30, req.signal)
    if (req.current()) result.value = r
  } catch (e) {
    if (req.current() && (e as Error).name !== 'AbortError') toastError(e, () => { void run() })
  } finally { if (req.current()) busy.value = false }
}
watch([q, lang], () => { clearTimeout(timer); timer = window.setTimeout(() => { void run() }, 250) })  // debounce typing
onBeforeUnmount(() => { clearTimeout(timer); seq.cancel() })
</script>

<template>
  <div class="search-page">
    <h1>{{ t('searchPage') }}</h1>
    <div class="row">
      <input v-model="q" class="grow" type="search" :placeholder="t('searchPlaceholder')" autofocus dir="auto" />
      <select v-model="lang"><option value="">{{ t('anyLang') }}</option><option value="fa">{{ t('persian') }}</option><option value="en">{{ t('english') }}</option></select>
    </div>
    <EmptyState v-if="!searchable(q)" icon="search" :title="t('searchHint')" />
    <p v-else-if="busy && !result" class="muted">{{ t('searching') }}</p>
    <template v-if="result && searchable(q)">
      <p v-if="result.indexing" class="small error">{{ t('searchIndexing') }}</p>
      <EmptyState v-if="!result.groups.length" icon="search" :title="t('searchNone')" data-testid="none" />
      <section v-for="g in result.groups" :key="g.video_id" class="panel group">
        <div class="row">
          <img v-if="g.has_thumb" :src="`/api/videos/${g.video_id}/thumb`" alt="" class="thumb" />
          <router-link :to="watchLink(g.video_id, g.hits[0]?.start ?? 0)" class="grow"><strong>{{ g.title }}</strong></router-link>
        </div>
        <ul class="hits">
          <li v-for="(h, i) in g.hits" :key="i">
            <router-link :to="watchLink(g.video_id, h.start)" class="hit">
              <span class="chip plain" dir="ltr">{{ formatTime(h.start) }}</span>
              <span class="snippet" dir="auto"><template v-for="(s, j) in h.segments" :key="j"><mark v-if="s.hit">{{ s.text }}</mark><template v-else>{{ s.text }}</template></template></span>
            </router-link>
          </li>
        </ul>
        <p v-if="g.total_hits > g.hits.length" class="small muted">+{{ g.total_hits - g.hits.length }} {{ t('searchMore') }}</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.search-page { display: grid; gap: .8rem; padding-top: .5rem; }
.thumb { width: 96px; border-radius: 8px; }
.hits { list-style: none; margin: .4rem 0 0; padding: 0; display: grid; gap: .2rem; }
.hit { display: flex; gap: .7rem; padding: .25rem .4rem; border-radius: 8px; }
.hit:hover { background: var(--raise); }
mark { background: transparent; color: var(--amber); font-weight: 700; }
</style>
