<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'
import { t } from '../i18n'
import { createModelLoader, fmtCost, fmtCtx, fmtPrice, type TaskName } from '../lib/modelList'
import { toastError } from '../toasts'
import type { LlmProvider, ModelInfo, ModelList } from '../types'

const props = defineProps<{ provider: LlmProvider; task: TaskName; modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

const uid = `mc-${Math.random().toString(36).slice(2, 8)}`
const list = ref<ModelList | null>(null)
const loading = ref(false)
const open = ref(false)
const query = ref('')
const editing = ref(false)
const active = ref(0)
const loader = createModelLoader((p, task, signal) => api.models(p, task, signal))

let reloads = 0
async function reload(): Promise<void> {
  const mine = ++reloads
  list.value = null; loading.value = true
  try {
    const r = await loader.load(props.provider, props.task)
    if (r && mine === reloads) list.value = r  // null = superseded by a newer request: ignore
  } catch (e) { if (mine === reloads) toastError(e) }  // the input stays usable for a manual id
  finally { if (mine === reloads) loading.value = false }
}
watch(() => [props.provider, props.task], () => { void reload() }, { immediate: true })
onBeforeUnmount(() => loader.abort())

const shown = computed(() => (editing.value ? query.value : props.modelValue))
const options = computed<ModelInfo[]>(() => {
  const q = query.value.trim().toLowerCase()
  const all = list.value?.models ?? []
  const f = editing.value && q ? all.filter((m) => m.id.toLowerCase().includes(q) || m.name.toLowerCase().includes(q)) : all
  return [...f].sort((a, b) => Number(b.role === 'recommended') - Number(a.role === 'recommended')).slice(0, 80)
})
const rec = computed(() => list.value?.recommendation ?? null)
const topMissing = computed(() => !!rec.value && !rec.value.top_available && !!rec.value.id)
const outdated = computed(() => list.value?.source === 'stale' || list.value?.source === 'fallback')
const showPrices = computed(() => props.provider !== 'ollama')

function choose(id: string): void {
  emit('update:modelValue', id)
  editing.value = false; open.value = false; query.value = ''
}
function onInput(e: Event): void {
  query.value = (e.target as HTMLInputElement).value
  editing.value = true; open.value = true; active.value = 0
}
function accept(): void {  // Enter picks the highlighted option, an exact id, or else takes the typed text as a manual id
  const typed = query.value.trim()
  const exact = options.value.find((m) => m.id.toLowerCase() === typed.toLowerCase())
  if (exact) return choose(exact.id)
  const o = options.value[active.value]
  if (open.value && o) return choose(o.id)  // matches exist: take the highlighted one
  if (typed) return choose(typed)
  open.value = false; editing.value = false
}
const navigated = ref(false)
function onKey(e: KeyboardEvent): void {
  if (e.key === 'ArrowDown') { e.preventDefault(); open.value = true; navigated.value = true; active.value = Math.min(active.value + 1, options.value.length - 1) }
  else if (e.key === 'ArrowUp') { e.preventDefault(); navigated.value = true; active.value = Math.max(active.value - 1, 0) }
  else if (e.key === 'Enter') { e.preventDefault(); accept(); navigated.value = false }
  else if (e.key === 'Escape') { open.value = false; editing.value = false; query.value = ''; navigated.value = false }
}
function onBlur(): void {
  const typed = query.value.trim()
  if (editing.value && typed && typed !== props.modelValue) emit('update:modelValue', typed)  // manual id on blur
  editing.value = false; open.value = false; query.value = ''
}
const roleLabel = (m: ModelInfo): string => (m.role === 'recommended' ? t('modelRecommended') : m.role ? t('role_' + m.role) : '')
const costOf = (m: ModelInfo): string => (props.task === 'lookup' ? '' : fmtCost(m.cost_30min, t('modelFree')))
</script>

<template>
  <div class="mc">
    <input
      role="combobox" dir="ltr" autocomplete="off" aria-autocomplete="list" :aria-expanded="open" :aria-controls="`${uid}-list`"
      :aria-activedescendant="open && options[active] ? `${uid}-o${active}` : undefined" :aria-label="t('task_' + task)"
      :value="shown" :placeholder="t('modelSearch')" @input="onInput" @focus="open = true" @keydown="onKey" @blur="onBlur"
    />
    <span v-if="loading" class="muted small">{{ t('modelLoading') }}</span>
    <ul v-show="open" :id="`${uid}-list`" role="listbox" class="mc-list">
      <li
        v-for="(m, i) in options" :id="`${uid}-o${i}`" :key="m.id" role="option" :aria-selected="m.id === modelValue"
        :class="{ on: i === active, rec: m.role === 'recommended' }" :title="m.reason" @mousedown.prevent="choose(m.id)" @mouseenter="active = i"
      >
        <span class="mc-name"><strong>{{ m.name }}</strong> <small class="muted" dir="ltr">{{ m.id }}</small></span>
        <span class="mc-meta">
          <span v-if="m.role" class="mc-badge" :class="m.role">{{ roleLabel(m) }}</span>
          <span v-if="m.free && m.role !== 'free'" class="mc-badge free">{{ t('modelFree') }}</span>
          <span v-if="showPrices && fmtPrice(m.price_in, m.price_out)" dir="ltr" :title="t('modelPrice')">{{ fmtPrice(m.price_in, m.price_out) }}</span>
          <span v-if="fmtCtx(m.ctx)" dir="ltr" :title="t('modelCtx')">{{ fmtCtx(m.ctx) }}</span>
          <span v-if="showPrices && costOf(m)" dir="ltr" :title="t('modelCost30')">{{ costOf(m) }}</span>
        </span>
        <small v-if="m.reason" class="muted mc-reason">{{ m.reason }}</small>
      </li>
      <li v-if="!options.length && !loading" class="muted mc-empty" role="option" aria-selected="false">{{ t('modelNone') }}</li>
    </ul>
    <p v-if="topMissing" class="small muted mc-note">
      {{ t('modelTopMissing') }} <code dir="ltr">{{ rec!.id }}</code>
      <button type="button" class="quiet" @click="choose(rec!.id!)">{{ t('useRecommended') }}</button>
    </p>
    <p v-if="outdated" class="small error mc-note">{{ t('modelStale') }}</p>
  </div>
</template>

<style scoped>
.mc { position: relative; display: inline-block; min-width: 20rem; max-width: 100%; }
.mc input { width: 100%; }
.mc-list { position: absolute; z-index: 20; inset-inline: 0; margin: 2px 0 0; padding: 0; list-style: none; max-height: 20rem; overflow: auto;
  background: var(--panel, #1b1b22); border: 1px solid var(--line, #333); border-radius: 8px; box-shadow: 0 8px 24px rgb(0 0 0 / 0.35); }
.mc-list li { display: grid; gap: 2px; padding: 0.45rem 0.7rem; cursor: pointer; }
.mc-list li.on { background: rgb(255 255 255 / 0.07); }
.mc-name { display: flex; gap: 0.5rem; align-items: baseline; flex-wrap: wrap; }
.mc-meta { display: flex; gap: 0.7rem; flex-wrap: wrap; font-size: 0.8rem; align-items: center; }
.mc-badge { padding: 0 0.45rem; border-radius: 999px; font-size: 0.72rem; border: 1px solid currentColor; }
.mc-badge.recommended { color: #e9b44c; } .mc-badge.free { color: #5fd08a; } .mc-badge.budget { color: #6fb7ff; } .mc-badge.premium { color: #c79bff; } .mc-badge.alternative { color: #aaa; }
.mc-reason { font-size: 0.75rem; }
.mc-note { margin: 0.3rem 0 0; }
</style>
