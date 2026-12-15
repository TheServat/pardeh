export interface SubInfo { lang: 'fa' | 'en' | 'fa-yt'; kind: string; provider?: string | null }
export interface Video {
  id: number; title: string; duration: number; source_url: string | null; youtube_id: string | null
  status: string; position: number; created_at: string; categories: string[]; tags: string[]
  subtitles: SubInfo[]; has_thumb: boolean; playable: boolean
  watched_at?: number | null; position_at?: number
  private?: boolean; no_sync?: boolean  // Hub: never shared with the community / not synced to my account at all
}
export interface Stats {
  watch_days: { day: string; seconds: number }[]; watch_total_seconds: number
  words: { saved_total: number; saved_recent: number; known: number }
  reviews: { total: number; recent: number; streak_days: number }
  top_sources: { name: string; kind: 'channel' | 'host' | 'local'; videos: number; seconds: number }[]
}
export interface Playlist { id: number; name: string; source_url: string | null; count: number }
export interface PlaylistDetail extends Omit<Playlist, 'count'> { videos: Video[] }
export interface Job {
  id: number; kind: 'resolve' | 'download' | 'transcribe' | 'translate' | 'subtitles' | 'summarize' | 'chapters' | 'subcheck' | 'hubsync'; lane: string; status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  progress: number; message: string; title: string; attempts: number; dedupe_key: string; payload: Record<string, unknown>
}
export interface NameCount { name: string; count: number }
export interface Settings {
  ui_language: 'fa' | 'en'; storage_root: string; library_folders: string[]; library_rev: number; default_sub_langs: ('fa' | 'en')[]; download_max_height: number
  cookies_from_browser: '' | 'firefox' | 'chrome' | 'edge' | 'brave'; cookies_file: string
  max_concurrent_downloads: number; stt_engine: string; stt_model: string; stt_device: string; stt_compute_type: string
  translation_provider: 'google' | 'builtin' | 'ollama' | 'openrouter' | 'gemini' | 'mcp-sampling' | 'agent'; ollama_url: string; ollama_model: string; ollama_num_ctx: number; polish_with_llm: boolean; polish_provider: 'ollama' | 'openrouter' | 'gemini'
  openrouter_model: string; gemini_model: string; translate_batch_size: number
  summary_provider: LlmProvider; summary_lang: 'fa' | 'en'; summary_length: SummaryLength; summary_ollama_model: string
  subscription_check_hours: number; lan_access: boolean; lan_port: number
  hub_sync: boolean; share_subtitles: boolean; hub_community: boolean  // Pisheyar Hub consent switches
  auto_update: boolean; tts_voice: string; tts_rate: number; tts_accent: '' | 'us' | 'gb'; tts_pause_video: boolean
  translation_mode: TranslationMode; translate_sentence_batch: number; translate_glossary: boolean; shorten_long_cues: boolean; max_cps: number; persian_digits: 'keep' | 'persian' | 'latin'
  task_models: Partial<Record<'translate' | 'polish' | 'summary' | 'chapters' | 'lookup', TaskModel>>
}
export type TranslationMode = 'auto' | 'google' | 'google+llm-fix' | 'llm' | 'local'
export interface GlossaryTerm { en: string; fa: string; keep: boolean }
export interface Glossary { transcript_hash: string; terms: GlossaryTerm[]; edited: boolean }
export interface TranslationInfo {
  mode: string; model?: string; sentences?: number; glossary_terms?: number; fallback_sentences?: number[]; shortened_cues?: number
  input_tokens?: number; output_tokens?: number; cached_tokens?: number; cost_usd?: number | null
}
export interface TaskModel { provider: 'google' | 'builtin' | 'ollama' | 'openrouter' | 'gemini' | 'mcp-sampling' | 'agent'; model: string }
export interface ModelInfo {
  id: string; name: string; ctx: number | null; price_in: number | null; price_out: number | null; free: boolean
  cost_30min: number | null; role: null | 'recommended' | 'alternative' | 'premium' | 'budget' | 'free'; reason: string
}
export interface ModelList {
  provider: string; task: string | null; source: 'live' | 'cache' | 'stale' | 'fallback'; models: ModelInfo[]
  recommendation: { id: string | null; reason: string; unavailable: string[]; top_available: boolean } | null
}
export interface SettingsResponse { settings: Settings; secrets: Record<string, string>; storage_root: string }
export type LinkKey = 'site' | 'repo' | 'releases'
export interface LicenseInfo { license: string; copyright: string; source: string; license_url: string; notices: string }
export interface SystemInfo {
  disk_free: number; disk_total: number; storage_root: string; ytdlp_version: string; deno: boolean; ffmpeg: boolean
  version: string; desktop: boolean; links: Record<LinkKey, string>
}
export interface DownloaderJob {
  id: number; state: 'running' | 'done' | 'failed'; phase: 'checking' | 'downloading' | 'verifying' | 'validating' | 'installing'
  outcome: '' | 'updated' | 'current'; error: string; detail: string; from: string; to: string; applied: boolean
}
/** GET /system/downloader: which yt-dlp is in use and how an update is going (error codes are `ytd_*`, texts live in i18nDownloader.ts). */
export interface DownloaderStatus {
  mode: 'wheel' | 'pip'; installed: string; bundled: string; source: 'bundled' | 'updated' | 'dev'; pending: string
  latest: string; checked_at: number | null; check_error: string; update_available: boolean
  bad: { version: string; reason: string } | null; can_revert: boolean; job: DownloaderJob | null
}
export interface CookieStatus { present: boolean; count: number; updated_at: number | null }

export type LlmProvider = 'ollama' | 'openrouter' | 'gemini'
export type SummaryLength = 'short' | 'detailed'
export interface Summary {
  video_id: number; lang: 'fa' | 'en'; length: SummaryLength; provider: string; model: string
  markdown: string; created_at: string; transcript_hash: string; stale: boolean
}
export interface SummaryRequest { lang: 'fa' | 'en'; length: SummaryLength; provider?: LlmProvider; force?: boolean }
export interface Chapter { start: number; title: string }
export interface Chapters { source: 'youtube' | 'llm' | null; chapters: Chapter[] }
export interface SearchSegment { text: string; hit: boolean }
export interface SearchHit { lang: string; start: number; segments: SearchSegment[] }
export interface SearchGroup { video_id: number; title: string; has_thumb: boolean; total_hits: number; hits: SearchHit[] }
export interface SearchResult { query: string; indexing: boolean; groups: SearchGroup[] }
export interface Subscription {
  id: number; url: string; title: string; kind: 'channel' | 'playlist'; max_height: number; auto_subs: boolean; translate: boolean
  paused: boolean; last_checked_at: number | null; last_error: string; fail_count: number; next_check_at: number | null; created_at: string
}
export interface SubscriptionInput { url: string; max_height?: number; auto_subs?: boolean; translate?: boolean; backfill?: number }
export interface LanPhone { address: string; seconds_ago: number; recent: boolean }
export interface LanInfo {
  enabled: boolean; listening: boolean; port: number; preferred_port: number; port_changed: boolean
  bind_error: '' | 'port_unavailable' | 'bind_failed'; addresses: string[]; link: string | null; phone: LanPhone | null
}

/** A downloadable local model (speech-to-text or offline translation) with its install state. */
export interface LocalModel {
  id: string; role: 'stt' | 'translate'; name: string; languages: string[]; size: number; ram_mb: number
  licence: string; licence_url: string; source_url: string; notice: string; attribution: string; optional: boolean; fits: boolean; recommended: boolean
  state: 'not_installed' | 'downloading' | 'installed' | 'failed'; bytes_done: number; bytes_total: number
  speed_bps: number; eta_s: number | null; error: string | null; cancelling?: boolean
}
export interface LocalModels { models: LocalModel[]; hardware: { ram_mb: number; gpu_name: string; vram_mb: number }; disk_free: number }

/** Pisheyar Hub (account, private sync, community subtitles): shapes of /api/hub/*. */
export type HubSigninPhase = 'idle' | 'pending' | 'denied' | 'expired' | 'error'
export type HubSyncState = 'disabled' | 'idle' | 'syncing' | 'offline' | 'error'
export interface HubSignin { phase: HubSigninPhase; user_code: string | null; verification_uri: string | null; expires_at: number | null }
export interface HubStatus {
  servers: string[]; reachable: boolean; via: string | null; signed_in: boolean
  account: { id: number; name: string; email: string; role: string } | null
  auth_error: null | 'expired' | 'revoked'
  signin: HubSignin
  sync: { enabled: boolean; state: HubSyncState; last_sync_at: number | null; pending: number; error: string | null; quota: { bytes: number; quota_bytes: number } | null }
}
export type CommunityLang = 'fa' | 'en'
export interface CommunityRevision {
  id: number; parent_id: number | null; author: string | null; stars_average: number | null; stars_count: number; score: number
  is_default: boolean; size: number; meta: { model?: string; provider?: string; mode?: string; cost?: number } | null; created_at: string | null
}
export interface CommunityTrack { revisions: CommunityRevision[]; selected_revision_id: number | null; has_local: boolean }
export interface CommunityInfo {
  available: boolean; reason: null | 'none' | 'no_youtube' | 'offline' | 'disabled' | 'error'
  tracks: Partial<Record<CommunityLang, CommunityTrack>>
}
/** Agents (MCP): clients that may use Pisheyar through the Model Context Protocol. */
export type McpScope = 'read' | 'learning' | 'library-write' | 'jobs' | 'models' | 'settings'
export interface McpClient { id: string; name: string; scopes: McpScope[]; created_at: number; last_used_at: number | null }
export interface McpConnected { client: string; agent: string; sampling: boolean; since: number; last_seen: number }
export interface McpStatus {
  enabled: boolean; endpoint: string; port: number; clients: McpClient[]; connected: McpConnected[]; tools: number; resources: number; prompts: number
  sampling_available: boolean; presets: Record<string, McpScope[]>; scopes: McpScope[]
}
export interface McpSnippet { file?: string; stdio: string; http: string }
export interface McpSnippets { claude_desktop: McpSnippet; claude_code: McpSnippet; cursor: McpSnippet; url: string }
export interface McpCreated { client: McpClient; token: string; token_file: string; snippets: McpSnippets }
export interface McpAuditEntry { at: number; client: string; action: string; outcome: string; scope: string; effect: string; args: string; detail: string }

/** One entry of the library folder list (GET/PUT /library/folders). Exactly one entry is the download folder. */
export interface LibraryFolder { path: string; download: boolean; available: boolean; writable: boolean; free: number | null; total: number | null; error: '' | 'missing' | 'not_dir' | 'unreadable' | 'not_writable' }
export interface LibraryFolders { rev: number; folders: LibraryFolder[] }
export interface RescanResult { videos: number; subtitles: number; skipped: number; unavailable: { path: string; error: string }[]; truncated: boolean }
