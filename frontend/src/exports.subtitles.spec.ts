import { beforeEach, describe, expect, it, vi } from 'vitest'
import { videoMenuItems } from './videoActions'
import type { Video } from './types'

vi.mock('./learningApi', () => ({ learningApi: { subtitleLink: vi.fn(async () => '/api/files/tok') } }))
const video = (langs: string[], playable = true) => ({ id: 3, title: 'x', duration: 60, source_url: null, youtube_id: null, status: 'ready', position: 0, created_at: '', categories: [], tags: [],
  subtitles: langs.map((lang) => ({ lang, kind: 'manual' })), has_thumb: false, playable }) as unknown as Video

describe('watch page export menu', () => {
  beforeEach(() => localStorage.clear())
  it('offers SRT and VTT per track and the MKV job only on the watch page', () => {
    const watch = videoMenuItems(video(['en', 'fa']), [], { onWatchPage: true })
    const subs = watch.find((i) => i.id === 'subs')!
    expect(subs.children!.map((c) => c.id)).toEqual(['sub:srt:en', 'sub:vtt:en', 'sub:srt:fa', 'sub:vtt:fa'])
    expect(watch.find((i) => i.id === 'mkv')?.disabled).toBe(false)
    expect(videoMenuItems(video(['en']), []).some((i) => i.id === 'subs' || i.id === 'mkv')).toBe(false)
  })
  it('disables the exports without subtitles', () => {
    const items = videoMenuItems(video([]), [], { onWatchPage: true })
    expect(items.find((i) => i.id === 'subs')?.disabled).toBe(true)
    expect(items.find((i) => i.id === 'mkv')?.disabled).toBe(true)
  })
  it('downloads through a fresh one-time link and sends the offset choice', async () => {
    const { downloadSubtitle, applyOffsetPref } = await import('./exports')
    const { learningApi } = await import('./learningApi')
    applyOffsetPref.value = true
    await downloadSubtitle(3, 'en', 'vtt')
    expect(learningApi.subtitleLink).toHaveBeenCalledWith(3, 'en', 'vtt', true)
  })
})
