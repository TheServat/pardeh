import { reactive } from 'vue'
import { learningApi } from './learningApi'

/** Comprehension % per video id, filled by the library page and read by the video cards. */
export const comprehension = reactive<Record<number, number | null>>({})

export async function loadComprehension(signal?: AbortSignal): Promise<void> {
  try {
    const m = await learningApi.libraryComprehension(signal)
    for (const [id, pct] of Object.entries(m)) comprehension[Number(id)] = pct
  } catch { /* the badge is optional */ }
}
