import { api } from './api'

/** Best-effort resume position save used by the mini player (a failure is not worth a toast). */
export const learningApiSavePosition = (id: number, position: number): Promise<void> =>
  api.savePosition(id, position).catch(() => undefined)
