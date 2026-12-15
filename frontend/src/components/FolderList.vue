<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError, api } from '../api'
import { t } from '../i18n'
import { inDesktopShell } from '../lib/desktop'
import { formatBytes } from '../lib/cues'
import { folderErrorText, pickFolders, splitPath } from '../lib/folders'
import { notify, quietError } from '../toasts'
import type { LibraryFolder, LibraryFolders, RescanResult } from '../types'
import Button from './Button.vue'
import Icon from './Icon.vue'

/**
 * The library folder list: any number of folders, exactly one of them the download folder.
 * Every change is a whole-list save against the revision this screen last saw (the server refuses a stale one). Saves are
 * queued one after another, so quick clicks never race each other, and a late response from an older request is ignored.
 */
const emit = defineEmits<{ changed: [info: LibraryFolders] }>()
const info = ref<LibraryFolders | null>(null)
const loadError = ref('')
const note = ref<{ text: string; bad: boolean } | null>(null)
const typing = ref(false)
const typed = ref('')
const scanning = ref(false)
const scan = ref<RescanResult | null>(null)
const pending = ref(0)  // saves queued or running
const desktop = inDesktopShell()
const root = ref<HTMLElement | null>(null)
let seq = 0
let queue: Promise<unknown> = Promise.resolve()
let alive = true
onBeforeUnmount(() => { alive = false })

const folders = computed(() => info.value?.folders ?? [])
const download = computed(() => folders.value.find((f) => f.download))
const say = (text: string, bad = false): void => { note.value = { text, bad } }

async function load(): Promise<void> {
  const mine = ++seq
  try {
    const r = await api.libraryFolders()
    if (!alive || mine !== seq) return  // an older answer must never overwrite a newer list
    info.value = r; loadError.value = ''; emit('changed', r)
  } catch (e) { if (alive && mine === seq) loadError.value = quietError(e) ?? t('fl_loadFailed') }
}
onMounted(load)

/** Queue one edit. `edit` computes the next list from the list as it is when its turn comes. */
function save(edit: (cur: LibraryFolders) => { folders: string[]; download: string } | null, ok?: string): Promise<boolean> {
  pending.value++
  const run = async (): Promise<boolean> => {
    const cur = info.value
    const next = cur && edit(cur)
    if (!cur || !next) return false
    const mine = ++seq
    try {
      const r = await api.saveLibraryFolders({ ...next, rev: cur.rev })
      if (!alive || mine !== seq) return true
      info.value = r; say(ok ?? ''); if (!ok) note.value = null
      emit('changed', r)
      return true
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) { say(t('fl_changed'), true); await load() }
      else say(e instanceof ApiError ? folderErrorText(e.message) : (quietError(e) ?? t('fl_loadFailed')), true)
      return false
    }
  }
  const p = queue.then(run, run)
  queue = p.finally(() => { pending.value-- })
  return p
}

const keyOf = (p: string): string => p.replace(/[\\/]+$/, '').toLowerCase()
function addPaths(paths: string[]): Promise<boolean> {
  return save((cur) => {
    const have = new Set(cur.folders.map((f) => keyOf(f.path)))
    const fresh = paths.filter((p) => { const k = keyOf(p); if (have.has(k)) return false; have.add(k); return true })
    if (!fresh.length) return null
    return { folders: [...cur.folders.map((f) => f.path), ...fresh], download: cur.folders.find((f) => f.download)!.path }
  })
}

async function add(): Promise<void> {
  const picked = await pickFolders(t('fl_pickTitle'))
  if (picked === null) { typing.value = true; return }  // no native dialog here: type the path instead
  if (picked.length) await addPaths(picked)
}
async function addTyped(): Promise<void> {
  const p = typed.value.trim()
  if (p && await addPaths([p])) { typed.value = ''; typing.value = false }
}
// Enter in the path box adds the path (never submits the surrounding form); ignored while an IME composes or a save runs.
function onEnter(e: KeyboardEvent): void {
  if (e.isComposing || pending.value > 0 || (e.target as HTMLElement).tagName === 'BUTTON') return
  void addTyped()
}
const makeDownload = (f: LibraryFolder): Promise<boolean> => save((cur) => ({ folders: cur.folders.map((x) => x.path), download: f.path }))
/** A failed save leaves the browser's radio on the new pick; once the save settles, re-bind the DOM to the model (the server's state). */
async function onRadio(f: LibraryFolder): Promise<void> {
  await makeDownload(f)
  if (!alive) return
  await nextTick()
  root.value?.querySelectorAll<HTMLInputElement>('input[name=fl-download]').forEach((r, i) => { r.checked = !!folders.value[i]?.download })
}
const remove = (f: LibraryFolder): Promise<boolean> => save((cur) => ({ folders: cur.folders.filter((x) => x.path !== f.path).map((x) => x.path), download: cur.folders.find((x) => x.download)!.path }), t('fl_removed'))
const copy = async (f: LibraryFolder): Promise<void> => { try { await navigator.clipboard.writeText(f.path); notify('success', t('fl_copied')) } catch (e) { say(quietError(e) ?? '', true) } }
const open = (f: LibraryFolder): Promise<void> => api.openLibraryFolder(f.path).catch((e) => say(quietError(e) ?? '', true))

async function rescan(): Promise<void> {
  if (scanning.value) return
  scanning.value = true; scan.value = null
  try { scan.value = await api.rescan(); await load() }
  catch (e) { say(e instanceof ApiError ? folderErrorText(e.message) : (quietError(e) ?? ''), true) }
  finally { scanning.value = false }
}
const scanText = computed(() => {
  const r = scan.value
  return r ? (r.videos || r.subtitles ? t('fl_scanDone').replace('{v}', String(r.videos)).replace('{s}', String(r.subtitles)) : t('fl_scanNothing')) : ''
})
const iso = (x: string): string => `\u2066${x}\u2069`  // keep "21.7 GB" in one piece inside RTL text
const status = (f: LibraryFolder): string => f.available ? (f.free != null && f.total ? t('fl_free').replace('{f}', iso(formatBytes(f.free))).replace('{t}', iso(formatBytes(f.total))) : '') : t('fl_unavailable')
const usedPct = (f: LibraryFolder): number => f.free != null && f.total ? Math.round((1 - f.free / f.total) * 100) : 0
</script>

<template>
  <div ref="root" class="fl" data-testid="folder-list">
    <p v-if="loadError" class="fl-error" role="alert">{{ loadError }} <Button size="sm" @click="load">{{ t('fl_retry') }}</Button></p>
    <ul v-if="info" class="fl-list" role="radiogroup" :aria-label="t('fl_list')" :aria-busy="pending > 0">
      <li v-for="f in folders" :key="f.path" class="fl-row" :class="{ down: f.download, off: !f.available }" :data-testid="f.download ? 'folder-row-download' : 'folder-row'">
        <span class="fl-ic" aria-hidden="true"><Icon :name="f.available ? 'folder' : 'warning'" :size="20" /></span>
        <div class="fl-main">
          <span class="fl-path" dir="ltr" :title="f.path" data-testid="folder-path"><span class="head">{{ splitPath(f.path).head }}</span><span class="tail">{{ splitPath(f.path).tail }}</span></span>
          <span class="fl-meta">
            <span v-if="f.download" class="fl-badge" data-testid="badge-download">{{ t('fl_downloadBadge') }}</span>
            <span :class="{ bad: !f.available }" data-testid="folder-status">{{ status(f) }}</span>
            <span v-if="f.available && !f.writable && f.download" class="bad">{{ t('fl_readOnly') }}</span>
          </span>
          <span v-if="f.available && f.total" class="fl-bar" aria-hidden="true"><i :style="{ inlineSize: usedPct(f) + '%' }" /></span>
          <span v-if="!f.available" class="fl-hint">{{ t('fl_unavailableHint') }}</span>
        </div>
        <div class="fl-actions">
          <label class="fl-radio" :class="{ on: f.download }">
            <input type="radio" name="fl-download" :checked="f.download" :disabled="!f.available || pending > 0" data-testid="folder-radio" @change="onRadio(f)" />
            <span>{{ t('fl_makeDownload') }}</span>
          </label>
          <Button v-if="desktop && f.available" round size="sm" variant="ghost" icon="external" :label="t('fl_open')" @click="open(f)" />
          <Button round size="sm" variant="ghost" icon="copy" :label="t('fl_copy')" data-testid="folder-copy" @click="copy(f)" />
          <Button round size="sm" variant="ghost" icon="delete" :label="f.download ? t('fl_removeBlocked') : t('fl_remove')" :disabled="f.download || pending > 0" data-testid="folder-remove" @click="remove(f)" />
        </div>
      </li>
    </ul>
    <p v-else-if="!loadError" class="muted small">…</p>

    <div class="fl-bottom">
      <Button icon="plus" :disabled="!info" data-testid="folder-add" @click="add">{{ t('fl_add') }}</Button>
      <Button icon="refresh" :loading="scanning" :disabled="!info" data-testid="folder-rescan" @click="rescan">{{ scanning ? t('fl_scanning') : t('fl_rescan') }}</Button>
    </div>
    <!-- A div, not a form: this list sits inside the settings form, and nested forms would make Enter submit (and save) both. -->
    <div v-if="typing" class="fl-type" @keydown.enter.prevent="onEnter">
      <label class="grow"><span class="sr-only">{{ t('fl_pathLabel') }}</span>
        <input v-model="typed" dir="ltr" :placeholder="t('fl_pathPh')" :aria-label="t('fl_pathLabel')" data-testid="folder-input" autocomplete="off" spellcheck="false" /></label>
      <Button type="button" variant="primary" :disabled="!typed.trim() || pending > 0" data-testid="folder-input-add" @click="addTyped">{{ t('fl_addPath') }}</Button>
    </div>
    <p v-if="note?.text" class="fl-note" :class="{ bad: note.bad }" :role="note.bad ? 'alert' : 'status'" data-testid="folder-note">{{ note.text }}</p>
    <div v-if="scan" class="fl-scan" role="status" data-testid="folder-scan">
      <p>{{ scanText }}</p>
      <p v-if="scan.unavailable.length" class="bad">{{ t('fl_scanSkipped') }}: <span v-for="u in scan.unavailable" :key="u.path" dir="ltr" class="mono">{{ u.path }}</span></p>
      <p v-if="scan.truncated" class="muted small">{{ t('fl_scanTruncated') }}</p>
    </div>
    <p v-if="download && !download.available" class="fl-note bad" role="alert">{{ t('fl_e_storage_unavailable') }}</p>
  </div>
</template>

<style scoped>
.fl { display: grid; gap: var(--s-3); min-inline-size: 0; }
.fl-list { list-style: none; margin: 0; padding: 0; display: grid; gap: var(--s-2); }
.fl-row { display: flex; align-items: center; gap: var(--s-3); padding: var(--s-3); border: 1px solid var(--line); border-radius: var(--r-md); background: var(--surface-2); min-inline-size: 0; }
.fl-row.down { border-color: var(--indigo); box-shadow: inset 0 0 0 1px var(--indigo-soft); }
.fl-row.off { border-style: dashed; background: transparent; }
.fl-ic { color: var(--indigo); display: grid; place-items: center; flex: none; }
.fl-row.off .fl-ic { color: var(--danger); }
.fl-main { flex: 1; min-inline-size: 0; display: grid; gap: .2rem; }
.fl-path { display: flex; min-inline-size: 0; font-family: ui-monospace, 'Cascadia Mono', Consolas, monospace; font-size: var(--fs-sm); text-align: left; }
.fl-path .head { flex: 0 1 auto; min-inline-size: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fl-path .tail { flex: none; white-space: nowrap; font-weight: 600; }
.fl-meta { display: flex; flex-wrap: wrap; gap: var(--s-2); align-items: center; font-size: var(--fs-xs); color: var(--muted); }
.fl-badge { background: var(--indigo-soft); color: var(--indigo); padding: .05rem .5rem; border-radius: 999px; font-weight: 600; }
.bad { color: var(--danger); }
.fl-hint { font-size: var(--fs-xs); color: var(--muted); }
.fl-bar { display: block; block-size: 4px; border-radius: 2px; background: var(--surface-3); overflow: hidden; max-inline-size: 16rem; }
.fl-bar i { display: block; block-size: 100%; background: var(--indigo); }
.fl-actions { display: flex; align-items: center; gap: var(--s-1); flex: none; }
.fl-radio { display: inline-flex; align-items: center; gap: .35rem; font-size: var(--fs-xs); color: var(--muted); padding: .25rem .5rem; border-radius: var(--r-sm); cursor: pointer; }
.fl-radio.on { color: var(--text); }
.fl-radio:hover { background: var(--hover); }
.fl-radio:has(input:focus-visible) { outline: 2px solid var(--focus); outline-offset: 2px; }
.fl-radio input { accent-color: var(--indigo-solid); margin: 0; }
.fl-bottom { display: flex; flex-wrap: wrap; gap: var(--s-2); }
.fl-type { display: flex; gap: var(--s-2); align-items: center; }
.fl-type .grow { flex: 1; }
.fl-type input { inline-size: 100%; }
.fl-note { margin: 0; font-size: var(--fs-sm); }
.fl-error { margin: 0; color: var(--danger); display: flex; gap: var(--s-2); align-items: center; }
.fl-scan { font-size: var(--fs-sm); display: grid; gap: .25rem; }
.fl-scan p { margin: 0; }
.mono { font-family: ui-monospace, Consolas, monospace; margin-inline-start: .4rem; }
@media (max-width: 720px) { .fl-row { flex-wrap: wrap; } .fl-actions { inline-size: 100%; justify-content: flex-end; } }
</style>
