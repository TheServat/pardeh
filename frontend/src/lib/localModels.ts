import type { LocalModel } from '../types'
import { formatBytes } from './cues'

/** Download progress 0..1 (0 when the total is unknown). */
export const progressOf = (m: Pick<LocalModel, 'bytes_done' | 'bytes_total'>): number =>
  m.bytes_total > 0 ? Math.min(Math.max(m.bytes_done / m.bytes_total, 0), 1) : 0

export const formatSpeed = (bps: number): string => (bps > 0 ? `${formatBytes(bps)}/s` : '')

/** "3:05" or "1:02:05"; empty when unknown. */
export function formatEta(seconds: number | null): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return ''
  const h = Math.floor(seconds / 3600), m = Math.floor((seconds % 3600) / 60), s = Math.floor(seconds % 60)
  const two = (n: number) => String(n).padStart(2, '0')
  return h ? `${h}:${two(m)}:${two(s)}` : `${m}:${two(s)}`
}

export const anyDownloading = (models: readonly LocalModel[]): boolean => models.some((m) => m.state === 'downloading')

export const byRole = (models: readonly LocalModel[], role: LocalModel['role']): LocalModel[] => models.filter((m) => m.role === role)

/** Installed speech models for the "model" select (plus automatic). */
export const installedStt = (models: readonly LocalModel[]): LocalModel[] => byRole(models, 'stt').filter((m) => m.state === 'installed')

/** Error key of a failed install, mapped to a translated message key. */
export const errorKey = (code: string | null): string => `err_${code && code.startsWith('model_') ? code : 'model_download_failed'}`

/** The model id inside a "model_missing:<id>" job or API message, or null. */
export const missingModelId = (message: string | undefined): string | null => /^model_missing:([a-z0-9.-]+)/.exec(message ?? '')?.[1] ?? null
