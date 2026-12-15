import { ref } from 'vue'
import type { Router } from 'vue-router'
import { api } from './api'
import { openExternalUrl, safeHttpUrl } from './lib/safeUrl'
import { t } from './i18n'
import { learningApi } from './learningApi'
import type { MenuItem } from './lib/menu'
import { notify, toastError } from './toasts'
import type { Playlist, Video } from './types'

/** Bumped after a video was deleted or changed from a menu so list pages reload. */
export const videosChanged = ref(0)

/** Menu entries for one video (card menu and watch-page menu share them). */
export function videoMenuItems(v: Video, playlists: Playlist[], opts: { onWatchPage?: boolean } = {}): MenuItem[] {
  const items: MenuItem[] = []
  if (!opts.onWatchPage) items.push({ id: 'open', label: t('menu_open'), icon: 'play', disabled: !v.playable })
  items.push({
    id: 'playlist', label: t('menu_addToPlaylist'), icon: 'playlist-add',
    children: playlists.length ? playlists.map((p) => ({ id: 'pl:' + p.id, label: p.name, icon: 'playlist' as const })) : [{ id: 'none', label: t('menu_noPlaylists'), disabled: true }],
  })
  if (v.playable) items.push({ id: 'watched', label: v.watched_at ? t('ln_markUnwatched') : t('ln_markWatched'), icon: 'check' })
  items.push({ id: 'tags', label: t('menu_editTags'), icon: 'tag' })
  if (v.source_url) items.push({ id: 'refetch', label: t('menu_refetch'), icon: 'refresh', separatorBefore: true })
  items.push({ id: 'generate', label: t('menu_generate'), icon: 'subtitles', disabled: !v.playable, separatorBefore: !v.source_url })
  items.push({ id: 'translate', label: t('menu_translate'), icon: 'translate', disabled: !v.playable })
  if (opts.onWatchPage) {  // downloads and the MKV job live on the watch page, where progress is shown
    const trackName: Record<string, string> = { en: t('english'), fa: t('persian'), 'fa-yt': t('persian') + ' (YouTube)' }
    const tracks = v.subtitles.map((s) => s.lang)
    items.push({
      id: 'subs', label: t('ln_exportSubs'), icon: 'download', separatorBefore: true, disabled: !tracks.length,
      children: tracks.flatMap((l) => (['srt', 'vtt'] as const).map((f) => ({ id: `sub:${f}:${l}`, label: `${f.toUpperCase()} - ${trackName[l] ?? l}` }))),
    })
    items.push({ id: 'mkv', label: t('ln_exportMkv'), icon: 'video', disabled: !v.playable || !tracks.length })
  }
  items.push({ id: 'summary', label: t('menu_summary'), icon: 'summary' })
  if (safeHttpUrl(v.source_url)) items.push({ id: 'source', label: t('menu_openSource'), icon: 'external', separatorBefore: true })
  if (v.playable) items.push({ id: 'reveal', label: t('menu_reveal'), icon: 'folder', separatorBefore: !v.source_url })
  items.push({ id: 'delete', label: t('menu_delete'), icon: 'delete', danger: true, confirm: true, separatorBefore: true })
  return items
}

/** Run a menu action; resolves to 'deleted' when the video is gone (callers leave the page). */
export async function runVideoAction(id: string, v: Video, router: Router): Promise<'deleted' | 'done'> {
  try {
    if (id === 'open') await router.push(`/watch/${v.id}`)
    else if (id.startsWith('pl:')) { await api.addToPlaylist(Number(id.slice(3)), v.id); notify('success', t('menu_added')) }
    else if (id === 'watched') { await api.setWatched(v.id, !v.watched_at); videosChanged.value++ }  // absolute value: a repeat is harmless
    else if (id === 'tags') await router.push({ path: `/watch/${v.id}`, hash: '#organize' })
    else if (id === 'summary') await router.push({ path: `/watch/${v.id}`, hash: '#insights' })
    else if (id === 'refetch') { await api.fetchSubs(v.id); notify('success', t('menu_queued')) }
    else if (id === 'generate') { await api.generate(v.id); notify('success', t('menu_queued')) }
    else if (id === 'translate') { await api.translate(v.id); notify('success', t('menu_queued')) }
    else if (id === 'source' && safeHttpUrl(v.source_url)) openExternalUrl(safeHttpUrl(v.source_url)!)
    else if (id === 'reveal') await learningApi.reveal(v.id)
    else if (id === 'delete') { await api.deleteVideo(v.id); videosChanged.value++; return 'deleted' }
  } catch (e) {
    // 409 on "add to playlist" means it is already there: not an error for the user
    if ((e as { status?: number }).status === 409) notify('success', t('menu_added')); else toastError(e)
  }
  return 'done'
}
