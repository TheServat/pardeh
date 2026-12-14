export interface SubInfo { lang: 'fa' | 'en' | 'fa-yt'; kind: string; provider?: string | null }
export interface Video {
  id: number; title: string; duration: number; source_url: string | null; youtube_id: string | null
  status: string; position: number; created_at: string; categories: string[]; tags: string[]
  subtitles: SubInfo[]; has_thumb: boolean; playable: boolean
  watched_at?: number | null; position_at?: number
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
  id: number; kind: 'resolve' | 'download' | 'transcribe' | 'translate' | 'subtitles' | 'summarize' | 'chapters' | 'subcheck'; lane: string; status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  progress: number; message: string; title: string; attempts: number; dedupe_key: string; payload: Record<string, unknown>
}
export interface NameCount { name: string; count: number }
export interface Settings {
  ui_language: 'fa' | 'en'; storage_root: string; default_sub_langs: ('fa' | 'en')[]; download_max_height: number
  cookies_from_browser: '' | 'firefox' | 'chrome' | 'edge' | 'brave'; cookies_file: string
  max_concurrent_downloads: number; stt_engine: string; stt_model: string; stt_device: string; stt_compute_type: string
  translation_provider: 'google' | 'ollama' | 'openrouter' | 'gemini'; ollama_url: string; ollama_model: string; ollama_num_ctx: number; polish_with_llm: boolean; polish_provider: 'ollama' | 'openrouter' | 'gemini'
  openrouter_model: string; gemini_model: string; translate_batch_size: number
  summary_provider: LlmProvider; summary_lang: 'fa' | 'en'; summary_length: SummaryLength; summary_ollama_model: string
  subscription_check_hours: number; lan_access: boolean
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
export interface TaskModel { provider: 'google' | 'ollama' | 'openrouter' | 'gemini'; model: string }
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
export interface SystemInfo {
  disk_free: number; disk_total: number; storage_root: string; ytdlp_version: string; deno: boolean; ffmpeg: boolean
  version: string; desktop: boolean; links: Record<LinkKey, string>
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
export interface LanInfo { enabled: boolean; listening: boolean; port: number; addresses: string[]; link: string | null }
