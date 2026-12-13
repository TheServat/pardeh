import { ref } from 'vue'

/** Video that keeps playing in the corner after the user leaves the watch page. */
export interface MiniState { id: number; title: string; src: string; poster?: string; position: number }
export const mini = ref<MiniState | null>(null)
export const openMini = (m: MiniState): void => { mini.value = m }
export const closeMini = (): void => { mini.value = null }

/** Only a video that was playing moves to the corner, and only when the next page is not a watch page. */
export function shouldMini(snapshot: { playing: boolean; time: number } | undefined, nextPath: string): boolean {
  return !!snapshot && snapshot.playing && !nextPath.startsWith('/watch/')
}
