export interface Bookmark { id: number; video_id: number; at_ms: number; note: string }
export interface SpriteInfo {
  status: 'ready' | 'pending' | 'unavailable'
  url?: string; interval?: number; count?: number; cols?: number; rows?: number; tile_w?: number; tile_h?: number
}
export interface WordCard {
  id: number; word: string; meaning: string; sentence: string; sentence_fa: string; video_id: number | null; video_title: string | null
  at: number; ease: number; interval_days: number; reps: number; due_at: number; created_at: string
}
export interface VocabularyPage { items: WordCard[]; total: number; due: number }
export interface Lookup { word: string; meaning: string; cached: boolean }
/** A word the user clicked in a subtitle line or the transcript. */
export interface WordPick { word: string; sentence: string; sentenceFa: string; time: number; x: number; y: number
  /** Bottom edge of the clicked word (client px); lets the card sit above or below the word without covering it. */
  y2?: number }
export type Offsets = Record<string, number>
