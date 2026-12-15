import { t } from './i18n'
import { reportBackendFail, reportBackendOk } from './lib/connection'
import type { ExtInfo } from './lib/browserExt'
import type { LicenseInfo, Glossary, GlossaryTerm, TranslationInfo, Chapters, ModelList, CookieStatus, Job, LanInfo, SearchResult, Subscription, SubscriptionInput, Summary, SummaryRequest, NameCount, Playlist, PlaylistDetail, Settings, SettingsResponse, SystemInfo, LinkKey, Video, LocalModels, LocalModel, HubStatus, HubSignin, CommunityInfo, CommunityLang, McpStatus, McpCreated, McpSnippets, McpClient, McpAuditEntry, LibraryFolders, RescanResult, DownloaderStatus } from './types'

/** Sent with every request: a custom header cannot be added by another site, so it doubles as CSRF protection (the engine requires it on writes). */
export const CLIENT_HEADER = { 'X-Oly-Client': 'web' }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function req<T>(method: string, url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let res: Response
  try {
    res = await fetch('/api' + url, {
      method, signal,
      headers: body !== undefined ? { ...CLIENT_HEADER, 'Content-Type': 'application/json' } : CLIENT_HEADER,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch (e) {
    if ((e as Error).name !== 'AbortError') reportBackendFail()  // could not reach the engine (an abort is our own doing)
    throw e
  }
  reportBackendOk()  // any answer, even an error status, proves the engine is there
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
  patchVideo: (id: number, body: { title?: string; categories?: string[]; tags?: string[]; private?: boolean; no_sync?: boolean }) => req<Video>('PATCH', `/videos/${id}`, body),
  deleteVideo: (id: number) => req<void>('DELETE', `/videos/${id}`),
  savePosition: (id: number, position: number) => req<void>('POST', `/videos/${id}/position`, { position }),
  setWatched: (id: number, watched: boolean) => req<void>('PUT', `/videos/${id}/watched`, { watched }),
  importPath: (path: string, copy_file = false) => req<{ id: number }>('POST', '/videos/import', { path, copy_file }),
  upload: async (file: File) => {
    const fd = new FormData(); fd.append('file', file)
    const res = await fetch('/api/videos/upload', { method: 'POST', body: fd, headers: CLIENT_HEADER })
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
  publicSettings: () => req<{ settings: Pick<Settings, 'ui_language' | 'summary_provider' | 'summary_lang' | 'summary_length' | 'auto_update' | 'tts_voice' | 'tts_rate' | 'tts_accent' | 'tts_pause_video'> }>('GET', '/settings/public'),  // allowed on LAN devices too
  saveSettings: (patch: Record<string, unknown>) => req<SettingsResponse>('PUT', '/settings', patch),
  setSecret: (key: string, value: string) => req<void>('PUT', '/settings/secret', { key, value }),
  system: () => req<SystemInfo>('GET', '/system'),
  licenses: () => req<LicenseInfo>('GET', '/licenses'),
  openLink: (key: LinkKey) => req<void>('POST', `/system/open-link/${key}`),
  openUrl: (url: string) => req<void>('POST', '/system/open-url', { url }),  // desktop only; the engine allowlists the host
  models: (provider: string, task: string, signal?: AbortSignal) => req<ModelList>('GET', `/models?provider=${provider}&task=${task}`, undefined, signal),
  localModels: (signal?: AbortSignal) => req<LocalModels>('GET', '/local-models', undefined, signal),
  installModel: (id: string) => req<LocalModel>('POST', `/local-models/${id}/install`),
  cancelModel: (id: string) => req<LocalModel>('POST', `/local-models/${id}/cancel`),
  deleteModel: (id: string) => req<void>('DELETE', `/local-models/${id}`),
  ollamaModels: () => req<{ available: boolean; models: string[] }>('GET', '/system/ollama-models'),
  cookieStatus: () => req<CookieStatus>('GET', '/cookies/status'),
  pairingToken: () => req<{ token: string }>('GET', '/cookies/pairing'),
  extensionInfo: () => req<ExtInfo>('GET', '/extension'),
  extensionReveal: () => req<void>('POST', '/extension/reveal'),
  extensionOpen: (browser: string, target: 'extensions' | 'store' | 'xpi') => req<void>('POST', '/extension/open', { browser, target }),
  extensionPair: (browser = '') => req<{ opened: boolean; url?: string }>('POST', '/extension/pair', { browser }),
  rotateToken: () => req<{ token: string }>('POST', '/cookies/pairing/rotate'),
  deleteCookies: () => req<void>('DELETE', '/cookies'),
  uploadCookies: (text: string) => req<{ count: number }>('POST', '/cookies/upload', { text }),
  testCookies: () => req<{ ok: boolean; code: string; detail?: string }>('POST', '/cookies/test'),
  testTranslation: () => req<{ ok: boolean; seconds?: number; tokens_per_second?: number | null; sample?: string[]; recommendation?: string; detail?: string }>('POST', '/translation/test'),
  rescan: () => req<RescanResult>('POST', '/library/rescan'),
  libraryFolders: () => req<LibraryFolders>('GET', '/library/folders'),
  saveLibraryFolders: (body: { folders: string[]; download: string; rev: number; create?: boolean }) => req<LibraryFolders>('PUT', '/library/folders', body),
  openLibraryFolder: (path: string) => req<void>('POST', '/library/folders/open', { path }),
  downloader: (signal?: AbortSignal) => req<DownloaderStatus>('GET', '/system/downloader', undefined, signal),
  checkDownloader: () => req<DownloaderStatus>('POST', '/system/downloader/check'),
  updateDownloader: () => req<DownloaderStatus>('POST', '/system/update-downloader'),
  revertDownloader: () => req<DownloaderStatus>('POST', '/system/downloader/revert'),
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
  hubStatus: (signal?: AbortSignal) => req<HubStatus>('GET', '/hub/status', undefined, signal),
  hubSignin: () => req<HubSignin>('POST', '/hub/signin'),
  hubOpenSignin: () => req<void>('POST', '/hub/signin/open'),
  hubCancelSignin: () => req<void>('DELETE', '/hub/signin'),
  hubSignout: () => req<void>('POST', '/hub/signout'),
  hubSync: () => req<void>('POST', '/hub/sync'),
  community: (videoId: number, signal?: AbortSignal) => req<CommunityInfo>('GET', `/hub/community/${videoId}`, undefined, signal),
  applyCommunity: (videoId: number, lang: CommunityLang, revision_id?: number) =>
    req<{ lang: CommunityLang; revision_id: number }>('POST', `/hub/community/${videoId}/apply`, { lang, revision_id }),
  mcpStatus: () => req<McpStatus>('GET', '/mcp'),
  mcpEnable: (enabled: boolean) => req<McpStatus>('PUT', '/mcp/enabled', { enabled }),
  mcpCreateClient: (name: string, preset: string) => req<McpCreated>('POST', '/mcp/clients', { name, preset }),
  mcpSnippets: (id: string) => req<McpSnippets>('GET', `/mcp/clients/${encodeURIComponent(id)}/snippets`),
  mcpSetScopes: (id: string, scopes: string[]) => req<McpClient>('PUT', `/mcp/clients/${encodeURIComponent(id)}/scopes`, { scopes }),
  mcpRevoke: (id: string) => req<void>('DELETE', `/mcp/clients/${encodeURIComponent(id)}`),
  mcpAudit: (limit = 100) => req<{ items: McpAuditEntry[] }>('GET', `/mcp/audit?limit=${limit}`),
  enterLan: (token: string) => req<void>('POST', '/lan/enter', { token }),
}
