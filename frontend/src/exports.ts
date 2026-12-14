import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { learningApi } from './learningApi'
import { describe } from './lib/progress'
import { jobs } from './stores'
import { toastError } from './toasts'
import type { Job } from './types'

/** "Apply the sync offset to downloaded subtitles", remembered; shared by the card and the menu. */
export const applyOffsetPref = ref(localStorage.getItem('pardeh.exportOffset') === '1')
watch(applyOffsetPref, (v) => localStorage.setItem('pardeh.exportOffset', v ? '1' : '0'))

/** Download one track as SRT or VTT through a fresh one-time link. */
export async function downloadSubtitle(videoId: number, lang: string, fmt: 'srt' | 'vtt'): Promise<void> {
  try { download(await learningApi.subtitleLink(videoId, lang, fmt, applyOffsetPref.value)) } catch (e) { toastError(e) }
}

export type ExportKind = 'anki' | 'mp3' | 'mkv'

/** Newest job of an export kind (for one video when given). */
export function latestExportJob(all: Iterable<Job>, kind: ExportKind, videoId?: number): Job | undefined {
  let best: Job | undefined
  for (const j of all) {
    if ((j.kind as string) !== 'export_' + kind) continue
    if (videoId !== undefined && j.payload?.video_id !== videoId) continue
    if (!best || j.id > best.id) best = j
  }
  return best
}

/** Start an export, follow its progress and download the file once when this tab's job finishes. */
export function useExport(kind: ExportKind, videoId?: () => number) {
  const progress = computed(() => describe(latestExportJob(jobs.values(), kind, videoId?.())))
  let waiting = false
  const start = async (): Promise<void> => {
    try {
      waiting = true
      if (kind === 'anki') await learningApi.exportAnki()
      else if (kind === 'mp3') await learningApi.exportMp3(videoId!())
      else await learningApi.exportMkv(videoId!())
    } catch (e) { waiting = false; toastError(e) }
  }
  const stop = watch(() => progress.value.state, async (now, before) => {
    if (!waiting) return  // a job started elsewhere or in an earlier session never triggers a surprise download
    if (now === 'done' && (before === 'running' || before === 'queued' || before === 'idle')) {
      waiting = false
      try { download(await learningApi.exportLink(kind, videoId?.())) } catch (e) { toastError(e) }
    } else if (now === 'failed') waiting = false
  })
  onBeforeUnmount(stop)
  return { progress, start }
}

/** Navigate to a one-time link; the server answers with an attachment so the page stays. */
export function download(url: string): void {
  const a = document.createElement('a')
  a.href = url; a.rel = 'noopener'; a.style.display = 'none'
  document.body.appendChild(a); a.click(); a.remove()
}
