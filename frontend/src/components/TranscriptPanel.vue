<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { t } from '../i18n'
import { formatTime } from '../lib/cues'
import { FOLLOW_PAUSE_MS, filterRows, rowAt, shouldFollow, type Row } from '../lib/transcript'
import { revealHeld } from '../lib/blur'
import { flatten, isolateLtr } from '../lib/subtitleView'
import { statusOf } from '../lib/wordStatus'
import { plain, tokenize } from '../lib/words'
import type { Bookmark, WordPick } from '../learningTypes'
import Button from './Button.vue'
import SpeakButton from './SpeakButton.vue'

const props = defineProps<{ rows: Row[]; time: number; bookmarks: Bookmark[]; collapsed: boolean; canEditFa: boolean; blurFa?: boolean; statuses?: Record<string, string> }>()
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
  const box = list.value
  const el = box?.querySelector<HTMLElement>(`[data-key="${props.rows[active.value]?.key}"]`)
  if (!box || !el) return
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  // Scroll only the list (never the page: scrollIntoView would drag the whole page along, e.g. under the sticky phone player).
  const top = el.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop - (box.clientHeight - el.clientHeight) / 2
  box.scrollTo({ top: Math.max(0, top), behavior: reduced ? 'auto' : 'smooth' })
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
      <Button variant="ghost" size="sm" round :icon="collapsed ? 'chevron-left' : 'chevron-right'" :label="collapsed ? t('ln_open') : t('ln_collapse')" :aria-expanded="!collapsed" @click="emit('toggle')" />
      <template v-if="!collapsed">
        <strong class="grow">{{ t('ln_transcript') }}</strong>
        <Button :variant="tab === 'lines' ? 'secondary' : 'ghost'" size="sm" icon="subtitles" :pressed="tab === 'lines'" @click="tab = 'lines'">{{ t('ln_lines') }}</Button>
        <Button :variant="tab === 'marks' ? 'secondary' : 'ghost'" size="sm" icon="bookmark" :pressed="tab === 'marks'" data-testid="marks-tab" @click="tab = 'marks'">{{ bookmarks.length }}</Button>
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
                <span class="row"><Button variant="primary" size="sm" icon="check" @click="saveEdit">{{ t('save') }}</Button><Button variant="ghost" size="sm" @click="editing = null">{{ t('cancel') }}</Button></span>
              </template>
              <template v-else>
                <template v-for="(tok, i) in tokenize(flatten(r.en))" :key="i">
                  <span v-if="tok.word" class="w" :class="'st-' + statusOf(statuses, tok.word)" role="button" tabindex="0" @click.stop="pick($event, r, tok.word)" @keydown.enter.stop="pick($event as unknown as MouseEvent, r, tok.word)">{{ tok.text }}</span>
                  <template v-else>{{ tok.text }}</template>
                </template>
                <SpeakButton :text="flatten(r.en)" />
                <Button v-if="canEdit(r, 'en')" class="edit" variant="ghost" size="sm" round icon="edit" :label="t('ln_editCue')" @click="startEdit('en', r)" />
              </template>
            </div>
            <div v-if="r.fa !== undefined" class="tr-fa" :class="{ blur: blurFa, reveal: revealHeld }" dir="rtl">
              <template v-if="isEditing(r, 'fa')">
                <textarea v-model="editing!.text" rows="2" dir="rtl" :aria-label="t('ln_editCue')" @keydown.ctrl.enter.prevent="saveEdit" @keydown.esc.stop="editing = null" />
                <span class="row"><Button variant="primary" size="sm" icon="check" @click="saveEdit">{{ t('save') }}</Button><Button variant="ghost" size="sm" @click="editing = null">{{ t('cancel') }}</Button></span>
              </template>
              <template v-else>{{ faText(r) }}<Button v-if="canEdit(r, 'fa')" class="edit" variant="ghost" size="sm" round icon="edit" :label="t('ln_editCue')" @click="startEdit('fa', r)" /></template>
            </div>
          </div>
        </article>
      </div>
      <Button v-if="!following && !query" class="follow-btn" variant="primary" size="sm" icon="chevron-down" @click="resume">{{ t('ln_followNow') }}</Button>
    </template>

    <div v-else-if="!collapsed" class="tr-list marks" data-testid="marks">
      <Button class="add-mark" variant="primary" icon="bookmark" @click="emit('bookmarkAdd')">{{ t('ln_addBookmark') }} <kbd>B</kbd></Button>
      <p v-if="!bookmarks.length" class="muted small pad">{{ t('ln_noBookmarks') }}</p>
      <div v-for="b in bookmarks" :key="b.id" class="mark-row">
        <button class="tr-time" dir="ltr" @click="emit('seek', b.at_ms / 1000)">{{ formatTime(b.at_ms / 1000) }}</button>
        <input :value="b.note" :placeholder="t('ln_notePlaceholder')" maxlength="500" :aria-label="t('ln_notePlaceholder')" @change="emit('bookmarkNote', b.id, ($event.target as HTMLInputElement).value)" />
        <Button class="mark-del" variant="ghost" size="sm" round icon="delete" :label="t('delete')" @click="emit('bookmarkDelete', b.id)" />
      </div>
    </div>
  </section>
</template>
