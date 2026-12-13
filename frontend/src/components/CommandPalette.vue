<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { locale, setLocale, t } from '../i18n'
import { rank, type PaletteItem } from '../lib/palette'

const open = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{ jobs: [] }>()
const router = useRouter()
const query = ref('')
const input = ref<HTMLInputElement>()
const cursor = ref(0)
const videos = ref<PaletteItem[]>([]); const lists = ref<PaletteItem[]>([])
let ctl: AbortController | null = null
let seq = 0
let timer = 0

const commands = computed<PaletteItem[]>(() => [
  { id: 'c:lib', kind: 'command', label: t('library'), to: '/' }, { id: 'c:pl', kind: 'command', label: t('playlists'), to: '/playlists' },
  { id: 'c:vocab', kind: 'command', label: t('ln_vocabulary'), to: '/vocabulary' }, { id: 'c:set', kind: 'command', label: t('settings'), to: '/settings' },
  { id: 'c:jobs', kind: 'command', label: t('jobs'), run: () => emit('jobs') },
  { id: 'c:lang', kind: 'command', label: t('language'), run: () => setLocale(locale.value === 'fa' ? 'en' : 'fa') },
])
const results = computed(() => rank([...commands.value, ...lists.value, ...videos.value], query.value))

async function search(): Promise<void> {
  ctl?.abort(); ctl = new AbortController()
  const mine = ++seq  // sequence check: only the newest query may fill the list
  try {
    const v = await api.videos({ q: query.value, limit: 8 }, ctl.signal)
    if (mine === seq) videos.value = v.map((x) => ({ id: 'v:' + x.id, kind: 'video', label: x.title, to: `/watch/${x.id}` }))
  } catch { /* aborted or offline: keep what is shown */ }
}
async function loadLists(): Promise<void> {
  lists.value = (await api.playlists()).map((p) => ({ id: 'p:' + p.id, kind: 'playlist', label: p.name, hint: String(p.count), to: `/playlists/${p.id}` }))
}
watch(query, () => { cursor.value = 0; clearTimeout(timer); timer = window.setTimeout(search, 200) })
watch(open, async (o) => {
  if (!o) { ctl?.abort(); return }
  query.value = ''; cursor.value = 0; seq++
  void search(); void loadLists().catch(() => undefined)
  await nextTick(); input.value?.focus()
})
function choose(it?: PaletteItem): void {
  if (!it) return
  open.value = false
  if (it.run) it.run(); else if (it.to) void router.push(it.to)
}
function onKey(e: KeyboardEvent): void {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); open.value = !open.value; return }
  if (!open.value) return
  if (e.key === 'Escape') open.value = false
  else if (e.key === 'ArrowDown') { e.preventDefault(); cursor.value = Math.min(cursor.value + 1, results.value.length - 1) }
  else if (e.key === 'ArrowUp') { e.preventDefault(); cursor.value = Math.max(cursor.value - 1, 0) }
  else if (e.key === 'Enter') { e.preventDefault(); choose(results.value[cursor.value]) }
}
onMounted(() => window.addEventListener('keydown', onKey, true))
onBeforeUnmount(() => { window.removeEventListener('keydown', onKey, true); ctl?.abort(); clearTimeout(timer) })
const kindLabel = (k: PaletteItem['kind']) => t('ln_kind_' + k)
</script>

<template>
  <div v-if="open" class="palette-backdrop" @pointerdown.self="open = false">
    <div class="palette" role="dialog" aria-modal="true" :aria-label="t('ln_palette')" data-testid="palette" data-no-shortcuts>
      <input ref="input" v-model="query" type="search" :placeholder="t('ln_palettePlaceholder')" :aria-label="t('ln_palette')" />
      <ul role="listbox">
        <li v-for="(it, i) in results" :key="it.id" role="option" :aria-selected="i === cursor" :class="{ cur: i === cursor }" @pointermove="cursor = i" @click="choose(it)">
          <span class="chip plain">{{ kindLabel(it.kind) }}</span><span class="grow">{{ it.label }}</span>
        </li>
        <li v-if="!results.length" class="muted">{{ t('noResults') }}</li>
      </ul>
    </div>
  </div>
</template>
