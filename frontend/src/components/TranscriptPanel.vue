<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { t } from '../i18n'
import { formatTime } from '../lib/cues'
import { FOLLOW_PAUSE_MS, filterRows, rowAt, shouldFollow, type Row } from '../lib/transcript'
import { flatten, isolateLtr } from '../lib/subtitleView'
import { plain, tokenize } from '../lib/words'
import type { Bookmark, WordPick } from '../learningTypes'

const props = defineProps<{ rows: Row[]; time: number; bookmarks: Bookmark[]; collapsed: boolean; canEditFa: boolean }>()
const emit = defineEmits<{
  seek: [seconds: number]; word: [pick: WordPick]; toggle: []
  edit: [e: { track: 'en' | 'fa'; index: number; text: string }]
  bookmarkAdd: []; bookmarkDelete: [id: number]; bookmarkNote: [id: number, note: string]
}>()

const query = ref('')
const list = ref<HTMLElement>()
const tab = ref<'lines' | 'marks'>('lines')
const shown = computed(() => filterRows(props.rows, query.value))
const active = computed(() => rowAt(props.rows, props.time))
const pausedUntil = ref(0)
const following = computed(() => shouldFollow(Date.now(), pausedUntil.value))
const editing = ref<{ track: 'en' | 'fa'; index: number; text: string; key: number } | null>(null)
let followTimer = 0

// User scrolling pauses auto-follow; it resumes by itself after a few quiet seconds.
function userScrolled(): void {
  pausedUntil.value = Date.now() + FOLLOW_PAUSE_MS
  clearTimeout(followTimer)
  followTimer = window.setTimeout(() => { pausedUntil.value = 0 }, FOLLOW_PAUSE_MS)
}
const resume = () => { pausedUntil.value = 0; clearTimeout(followTimer); void follow() }
onBeforeUnmount(() => clearTimeout(followTimer))

async function follow(): Promise<void> {
  await nextTick()
  const el = list.value?.querySelector<HTMLElement>(`[data-key="${props.rows[active.value]?.key}"]`)
  if (!el) return
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  el.scrollIntoView({ block: 'center', behavior: reduced ? 'auto' : 'smooth' })
}
watch(active, () => { if (!props.collapsed && tab.value === 'lines' && !query.value && Date.now() >= pausedUntil.value) void follow() })

const faText = (r: Row) => isolateLtr(flatten(r.fa ?? ''))
function pick(e: MouseEvent, r: Row, word: string): void {
  emit('word', { word, sentence: plain(flatten(r.en ?? '')), sentenceFa: plain(flatten(r.fa ?? '')), time: r.start, x: e.clientX, y: e.clientY })
}
function startEdit(track: 'en' | 'fa', r: Row): void {
  const index = track === 'en' ? r.enIndex : r.faIndexes[0]
  const text = track === 'en' ? r.en : r.fa
  if (index === undefined || text === undefined) return
  editing.value = { track, index, text, key: r.key }
}
function saveEdit(): void {
  const e = editing.value
  if (!e || !e.text.trim()) return
  emit('edit', { track: e.track, index: e.index, text: e.text })
  editing.value = null
}
const isEditing = (r: Row, track: 'en' | 'fa') => editing.value?.key === r.key && editing.value.track === track
const canEdit = (r: Row, track: 'en' | 'fa') => (track === 'en' ? r.enIndex !== undefined : props.canEditFa && r.faIndexes.length === 1)
</script>

<template>
  <section class="transcript" :class="{ collapsed }" data-testid="transcript" data-no-shortcuts>
    <header class="tr-head">
      <button class="quiet" :aria-expanded="!collapsed" :title="collapsed ? t('ln_open') : t('ln_collapse')" @click="emit('toggle')">{{ collapsed ? '‹' : '›' }}</button>
      <template v-if="!collapsed">
        <strong class="grow">{{ t('ln_transcript') }}</strong>
        <button class="quiet" :class="{ on: tab === 'lines' }" @click="tab = 'lines'">{{ t('ln_lines') }}</button>
        <button class="quiet" :class="{ on: tab === 'marks' }" data-testid="marks-tab" @click="tab = 'marks'">{{ t('ln_bookmarks') }} ({{ bookmarks.length }})</button>
      </template>
    </header>

    <template v-if="!collapsed && tab === 'lines'">
      <input v-model="query" class="tr-search" type="search" :placeholder="t('ln_searchTranscript')" :aria-label="t('ln_searchTranscript')" />
      <div ref="list" class="tr-list" @wheel.passive="userScrolled" @touchmove.passive="userScrolled" @pointerdown="userScrolled">
        <p v-if="!rows.length" class="muted small pad">{{ t('noSub') }}</p>
        <p v-else-if="!shown.length" class="muted small pad">{{ t('noResults') }}</p>
        <article v-for="r in shown" :key="r.key" class="tr-row" :class="{ now: rows[active]?.key === r.key }" :data-key="r.key">
          <button class="tr-time" dir="ltr" @click="emit('seek', r.start)">{{ formatTime(r.start) }}</button>
          <div class="tr-text">
            <div v-if="r.en !== undefined" class="tr-en" dir="ltr">
              <template v-if="isEditing(r, 'en')">
                <textarea v-model="editing!.text" rows="2" dir="ltr" :aria-label="t('ln_editCue')" @keydown.ctrl.enter.prevent="saveEdit" @keydown.esc.stop="editing = null" />
                <span class="row"><button class="primary" @click="saveEdit">{{ t('save') }}</button><button class="quiet" @click="editing = null">{{ t('cancel') }}</button></span>
              </template>
              <template v-else>
                <template v-for="(tok, i) in tokenize(flatten(r.en))" :key="i">
                  <span v-if="tok.word" class="w" role="button" tabindex="0" @click.stop="pick($event, r, tok.word)" @keydown.enter.stop="pick($event as unknown as MouseEvent, r, tok.word)">{{ tok.text }}</span>
                  <template v-else>{{ tok.text }}</template>
                </template>
                <button v-if="canEdit(r, 'en')" class="quiet edit" :title="t('ln_editCue')" @click="startEdit('en', r)">✎</button>
              </template>
            </div>
            <div v-if="r.fa !== undefined" class="tr-fa" dir="rtl">
              <template v-if="isEditing(r, 'fa')">
                <textarea v-model="editing!.text" rows="2" dir="rtl" :aria-label="t('ln_editCue')" @keydown.ctrl.enter.prevent="saveEdit" @keydown.esc.stop="editing = null" />
                <span class="row"><button class="primary" @click="saveEdit">{{ t('save') }}</button><button class="quiet" @click="editing = null">{{ t('cancel') }}</button></span>
              </template>
              <template v-else>{{ faText(r) }}<button v-if="canEdit(r, 'fa')" class="quiet edit" :title="t('ln_editCue')" @click="startEdit('fa', r)">✎</button></template>
            </div>
          </div>
        </article>
      </div>
      <button v-if="!following && !query" class="follow-btn" @click="resume">{{ t('ln_followNow') }}</button>
    </template>

    <div v-else-if="!collapsed" class="tr-list marks" data-testid="marks">
      <button class="primary add-mark" @click="emit('bookmarkAdd')">＋ {{ t('ln_addBookmark') }} <kbd>B</kbd></button>
      <p v-if="!bookmarks.length" class="muted small pad">{{ t('ln_noBookmarks') }}</p>
      <div v-for="b in bookmarks" :key="b.id" class="mark-row">
        <button class="tr-time" dir="ltr" @click="emit('seek', b.at_ms / 1000)">{{ formatTime(b.at_ms / 1000) }}</button>
        <input :value="b.note" :placeholder="t('ln_notePlaceholder')" maxlength="500" :aria-label="t('ln_notePlaceholder')" @change="emit('bookmarkNote', b.id, ($event.target as HTMLInputElement).value)" />
        <button class="quiet danger-q" :title="t('delete')" @click="emit('bookmarkDelete', b.id)">✕</button>
      </div>
    </div>
  </section>
</template>
