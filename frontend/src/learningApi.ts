import { req } from './api'
import type { Bookmark, Lookup, Offsets, SpriteInfo, VocabularyPage, WordCard } from './learningTypes'
import type { Video } from './types'

const enc = encodeURIComponent

/** Learning and viewing-aid endpoints (see backend api/learning.py). Every read takes an AbortSignal. */
export const learningApi = {
  lookup: (word: string, signal?: AbortSignal) => req<Lookup>('GET', `/words/lookup?word=${enc(word)}`, undefined, signal),
  saveWord: (w: { word: string; meaning: string; sentence: string; sentence_fa: string; video_id: number | null; at: number }) =>
    req<WordCard>('POST', '/vocabulary', w),
  vocabulary: (p: { q?: string; due?: boolean; limit?: number }, signal?: AbortSignal) => {
    const q = new URLSearchParams()
    if (p.q) q.set('q', p.q)
    if (p.due) q.set('due', 'true')
    if (p.limit) q.set('limit', String(p.limit))
    return req<VocabularyPage>('GET', '/vocabulary?' + q, undefined, signal)
  },
  deleteWord: (id: number) => req<void>('DELETE', `/vocabulary/${id}`),
  review: (id: number, quality: number, seen_reps: number) =>
    req<{ applied: boolean; card: WordCard }>('POST', `/vocabulary/${id}/review`, { quality, seen_reps }),

  bookmarks: (id: number, signal?: AbortSignal) => req<Bookmark[]>('GET', `/videos/${id}/bookmarks`, undefined, signal),
  addBookmark: (id: number, at: number, note = '') => req<Bookmark>('POST', `/videos/${id}/bookmarks`, { at, note }),
  noteBookmark: (id: number, bid: number, note: string) => req<Bookmark>('PATCH', `/videos/${id}/bookmarks/${bid}`, { note }),
  deleteBookmark: (id: number, bid: number) => req<void>('DELETE', `/videos/${id}/bookmarks/${bid}`),

  offsets: (id: number, signal?: AbortSignal) => req<Offsets>('GET', `/videos/${id}/offsets`, undefined, signal),
  setOffset: (id: number, track: string, offset: number) => req<Offsets>('PUT', `/videos/${id}/offsets/${track}`, { offset }),
  editCue: (id: number, track: string, index: number, text: string, expected: string | null) =>
    req<{ index: number; text: string }>('PUT', `/videos/${id}/subtitles/${track}/cues/${index}`, { text, expected }),

  sprite: (id: number, signal?: AbortSignal) => req<SpriteInfo>('GET', `/videos/${id}/sprite`, undefined, signal),
  reveal: (id: number) => req<void>('POST', `/videos/${id}/reveal`),
  knownWord: (word: string) => req<{ lemma: string }>('POST', '/words/known', { word }),
  unknownWord: (word: string) => req<void>('DELETE', `/words/known/${encodeURIComponent(word)}`),
  wordStatuses: (id: number, signal?: AbortSignal) => req<Record<string, string>>('GET', `/videos/${id}/words`, undefined, signal),
  comprehension: (id: number, signal?: AbortSignal) => req<{ percent: number | null; known: number; total: number }>('GET', `/videos/${id}/comprehension`, undefined, signal),
  libraryComprehension: (signal?: AbortSignal) => req<Record<number, number | null>>('GET', '/library/comprehension', undefined, signal),
  exportAnki: () => req<unknown>('POST', '/exports/anki'),
  exportMp3: (id: number) => req<unknown>('POST', `/videos/${id}/export/mp3`),
  exportMkv: (id: number) => req<unknown>('POST', `/videos/${id}/export/mkv`),
  subtitleLink: async (id: number, lang: string, fmt: 'srt' | 'vtt', offset: boolean) =>
    (await req<{ url: string }>('GET', `/exports/link?kind=${fmt}&video_id=${id}&lang=${enc(lang)}&offset=${offset}`)).url,
  exportLink: async (kind: string, videoId?: number) => (await req<{ url: string }>('GET', `/exports/link?kind=${kind}${videoId !== undefined ? '&video_id=' + videoId : ''}`)).url,
  continueWatching: (signal?: AbortSignal) => req<Video[]>('GET', '/continue', undefined, signal),
}
