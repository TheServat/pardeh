import { ref } from 'vue'

/** True while the reveal key (H) is held; shared by the overlay and the transcript. */
export const revealHeld = ref(false)

const key = (videoId: number) => `pardeh.blur.${videoId}`
export const loadBlur = (videoId: number): boolean => localStorage.getItem(key(videoId)) === '1'
export const saveBlur = (videoId: number, on: boolean): void => { if (on) localStorage.setItem(key(videoId), '1'); else localStorage.removeItem(key(videoId)) }

/** What the H key does: plain press reveals while held, Shift+H toggles blurring for the video. */
export function blurKeyAction(e: { key: string; shiftKey: boolean; repeat: boolean; ctrlKey?: boolean; metaKey?: boolean; altKey?: boolean }): 'reveal' | 'toggle' | null {
  if (e.key.toLowerCase() !== 'h' || e.ctrlKey || e.metaKey || e.altKey) return null
  if (e.shiftKey) return e.repeat ? null : 'toggle'
  return 'reveal'
}
