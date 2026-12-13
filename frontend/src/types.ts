export interface SubInfo { lang: 'fa' | 'en' | 'fa-yt'; kind: string; provider?: string | null }
export interface Video {
  id: number; title: string; duration: number; source_url: string | null; youtube_id: string | null
  status: string; position: number; created_at: string; categories: string[]; tags: string[]
  subtitles: SubInfo[]; has_thumb: boolean; playable: boolean
}
export interface Playlist { id: number; name: string; source_url: string | null; count: number }
export interface PlaylistDetail extends Omit<Playlist, 'count'> { videos: Video[] }
export interface Job {
  id: number; kind: 'resolve' | 'download' | 'transcribe' | 'translate' | 'subtitles'; lane: string; status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  progress: number; message: string; title: string; attempts: number; dedupe_key: string; payload: Record<string, unknown>
}
export interface NameCount { name: string; count: number }
export interface Settings {
  ui_language: 'fa' | 'en'; storage_root: string; default_sub_langs: ('fa' | 'en')[]; download_max_height: number
  cookies_from_browser: '' | 'firefox' | 'chrome' | 'edge' | 'brave'; cookies_file: string
  max_concurrent_downloads: number; stt_engine: string; stt_model: string; stt_device: string; stt_compute_type: string
  translation_provider: 'google' | 'ollama' | 'openrouter' | 'gemini'; ollama_url: string; ollama_model: string; ollama_num_ctx: number; polish_with_llm: boolean; polish_provider: 'ollama' | 'openrouter' | 'gemini'
  openrouter_model: string; gemini_model: string; translate_batch_size: number
}
export interface SettingsResponse { settings: Settings; secrets: Record<string, string>; storage_root: string }
export interface SystemInfo { disk_free: number; disk_total: number; storage_root: string; ytdlp_version: string; deno: boolean; ffmpeg: boolean }
export interface CookieStatus { present: boolean; count: number; updated_at: number | null }
