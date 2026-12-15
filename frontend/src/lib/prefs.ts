/** Settings the whole page reads (update behaviour, pronunciation). Filled from the server settings; Settings re-applies after a save. */
import { reactive } from 'vue'
import type { Settings } from '../types'

export type Accent = '' | 'us' | 'gb'
export interface SpeechPrefs { voice: string; rate: number; accent: Accent; pauseVideo: boolean }

export const prefs = reactive<{ autoUpdate: boolean; speech: SpeechPrefs }>({
  autoUpdate: true,
  speech: { voice: '', rate: 1, accent: '', pauseVideo: false },
})

type Source = Pick<Settings, 'auto_update' | 'tts_voice' | 'tts_rate' | 'tts_accent' | 'tts_pause_video'>
export function applySettings(s: Partial<Source>): void {
  if (s.auto_update !== undefined) prefs.autoUpdate = s.auto_update
  if (s.tts_voice !== undefined) prefs.speech.voice = s.tts_voice
  if (s.tts_rate !== undefined) prefs.speech.rate = s.tts_rate
  if (s.tts_accent !== undefined) prefs.speech.accent = s.tts_accent
  if (s.tts_pause_video !== undefined) prefs.speech.pauseVideo = s.tts_pause_video
}
