import { t } from './i18n'
import type { Glossary, GlossaryTerm, TranslationInfo, Chapters, ModelList, CookieStatus, Job, LanInfo, SearchResult, Subscription, SubscriptionInput, Summary, SummaryRequest, NameCount, Playlist, PlaylistDetail, SettingsResponse, SystemInfo, LinkKey, Video } from './types'

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function req<T>(method: string, url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch('/api' + url, {
    method, signal,
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    let msg = res.statusText
    try {
      const d = await res.json()
      msg = typeof d.detail === 'string' ? d.detail : JSON.stringify(d.detail)
    } catch { msg = res.status === 404 || res.status >= 500 ? t('err_bad_response') : res.statusText }
    throw new ApiError(res.status, msg)
  }
  if (res.status === 204) return undefined as T
  try { return (await res.json()) as T } catch { throw new ApiError(res.status, t('err_bad_response')) }
}

export const api = {
  videos: (p: Record<string, string | number | undefined>, signal?: AbortSignal) => {
    const q = new URLSearchParams()
    for (const [k, v] of Object.entries(p)) if (v !== undefined && v !== '') q.set(k, String(v))
    return req<Video[]>('GET', '/videos?' + q, undefined, signal)
  },
  video: (id: number) => req<Video>('GET', `/videos/${id}`),
  patchVideo: (id: number, body: { title?: string; categories?: string[]; tags?: string[] }) => req<Video>('PATCH', `/videos/${id}`, body),
  deleteVideo: (id: number) => req<void>('DELETE', `/videos/${id}`),
  savePosition: (id: number, position: number) => req<void>('POST', `/videos/${id}/position`, { position }),
  setWatched: (id: number, watched: boolean) => req<void>('PUT', `/videos/${id}/watched`, { watched }),
  importPath: (path: string, copy_file = false) => req<{ id: number }>('POST', '/videos/import', { path, copy_file }),
  upload: async (file: File) => {
    const fd = new FormData(); fd.append('file', file)
    const res = await fetch('/api/videos/upload', { method: 'POST', body: fd })
    if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => ({}))).detail ?? res.statusText)
    return (await res.json()) as { id: number }
  },
  subtitleText: async (id: number, lang: string, signal?: AbortSignal) => {
    const res = await fetch(`/api/videos/${id}/subtitles/${lang}`, { signal })
    return res.ok ? await res.text() : null
  },
  generate: (id: number) => req<Job>('POST', `/videos/${id}/subtitles/generate`),
  fetchSubs: (id: number) => req<Job>('POST', `/videos/${id}/subtitles/fetch`),
  translate: (id: number) => req<Job>('POST', `/videos/${id}/subtitles/translate`),
  glossary: (id: number) => req<Glossary>('GET', `/videos/${id}/glossary`),
  saveGlossary: (id: number, terms: GlossaryTerm[]) => req<Glossary>('PUT', `/videos/${id}/glossary`, { terms }),
  resetGlossary: (id: number) => req<void>('DELETE', `/videos/${id}/glossary`),
  translationInfo: (id: number, lang: string) => req<{ info: TranslationInfo | null }>('GET', `/videos/${id}/translation/${lang}`),
  categories: () => req<NameCount[]>('GET', '/categories'),
  tags: () => req<NameCount[]>('GET', '/tags'),
  playlists: () => req<Playlist[]>('GET', '/playlists'),
  playlist: (id: number) => req<PlaylistDetail>('GET', `/playlists/${id}`),
  createPlaylist: (name: string, video_ids: number[] = []) => req<PlaylistDetail>('POST', '/playlists', { name, video_ids }),
  deletePlaylist: (id: number) => req<void>('DELETE', `/playlists/${id}`),
  addToPlaylist: (id: number, video_id: number) => req<PlaylistDetail>('POST', `/playlists/${id}/items`, { video_id }),
  removeFromPlaylist: (id: number, vid: number) => req<void>('DELETE', `/playlists/${id}/items/${vid}`),
  translatePlaylist: (id: number) => req<Job[]>('POST', `/playlists/${id}/subtitles/translate`),
  generatePlaylist: (id: number) => req<Job[]>('POST', `/playlists/${id}/subtitles/generate`),
  download: (url: string) => req<Job>('POST', '/downloads', { url }),
  jobs: () => req<Job[]>('GET', '/jobs'),
  cancelJob: (id: number) => req<Job>('POST', `/jobs/${id}/cancel`),
  retryJob: (id: number) => req<Job>('POST', `/jobs/${id}/retry`),
  clearJobs: () => req<void>('DELETE', '/jobs'),
  settings: () => req<SettingsResponse>('GET', '/settings'),
  saveSettings: (patch: Record<string, unknown>) => req<SettingsResponse>('PUT', '/settings', patch),
  setSecret: (key: string, value: string) => req<void>('PUT', '/settings/secret', { key, value }),
  system: () => req<SystemInfo>('GET', '/system'),
  openLink: (key: LinkKey) => req<void>('POST', `/system/open-link/${key}`),
  models: (provider: string, task: string, signal?: AbortSignal) => req<ModelList>('GET', `/models?provider=${provider}&task=${task}`, undefined, signal),
  ollamaModels: () => req<{ available: boolean; models: string[] }>('GET', '/system/ollama-models'),
  cookieStatus: () => req<CookieStatus>('GET', '/cookies/status'),
  pairingToken: () => req<{ token: string }>('GET', '/cookies/pairing'),
  rotateToken: () => req<{ token: string }>('POST', '/cookies/pairing/rotate'),
  deleteCookies: () => req<void>('DELETE', '/cookies'),
  uploadCookies: (text: string) => req<{ count: number }>('POST', '/cookies/upload', { text }),
  testCookies: () => req<{ ok: boolean; code: string; detail?: string }>('POST', '/cookies/test'),
  testTranslation: () => req<{ ok: boolean; seconds?: number; tokens_per_second?: number | null; sample?: string[]; recommendation?: string; detail?: string }>('POST', '/translation/test'),
  rescan: () => req<{ videos: number; subtitles: number; skipped: number }>('POST', '/library/rescan'),
  updateDownloader: () => req<{ before: string; after: string }>('POST', '/system/update-downloader'),
  summary: (id: number, lang: string, length: string, signal?: AbortSignal) =>
    req<Summary>('GET', `/videos/${id}/summary?lang=${lang}&length=${length}`, undefined, signal),
  requestSummary: (id: number, body: SummaryRequest) => req<{ cached: boolean; job: Job | null }>('POST', `/videos/${id}/summary`, body),
  deleteSummary: (id: number, lang: string, length: string) => req<void>('DELETE', `/videos/${id}/summary?lang=${lang}&length=${length}`),
  chapters: (id: number, signal?: AbortSignal) => req<Chapters>('GET', `/videos/${id}/chapters`, undefined, signal),
  generateChapters: (id: number, body: { lang?: string; provider?: string; force?: boolean } = {}) => req<Job>('POST', `/videos/${id}/chapters/generate`, body),
  deleteChapters: (id: number) => req<void>('DELETE', `/videos/${id}/chapters`),
  search: (q: string, lang = '', limit = 30, signal?: AbortSignal) =>
    req<SearchResult>('GET', `/search?${new URLSearchParams({ q, lang, limit: String(limit) })}`, undefined, signal),
  reindex: () => req<{ indexed: number }>('POST', '/search/reindex'),
  subscriptions: () => req<Subscription[]>('GET', '/subscriptions'),
  addSubscription: (body: SubscriptionInput) => req<Subscription>('POST', '/subscriptions', body),
  patchSubscription: (id: number, body: Partial<Pick<Subscription, 'max_height' | 'auto_subs' | 'translate' | 'paused'>>) => req<Subscription>('PATCH', `/subscriptions/${id}`, body),
  deleteSubscription: (id: number) => req<void>('DELETE', `/subscriptions/${id}`),
  checkSubscription: (id: number) => req<Job>('POST', `/subscriptions/${id}/check`),
  lan: () => req<LanInfo>('GET', '/lan'),
  rotateLan: () => req<LanInfo>('POST', '/lan/rotate'),
  enterLan: (token: string) => req<void>('POST', '/lan/enter', { token }),
}
