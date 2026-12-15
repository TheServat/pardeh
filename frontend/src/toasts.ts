import { reactive } from 'vue'
import { ApiError } from './api'
import { t } from './i18n'

export interface Toast { id: number; kind: 'info' | 'success' | 'error'; text: string; detail?: string; retry?: () => void }
export const toasts = reactive<Toast[]>([])
let seq = 0

export function dismiss(id: number): void {
  const i = toasts.findIndex((x) => x.id === id)
  if (i >= 0) toasts.splice(i, 1)
}

export function notify(kind: Toast['kind'], text: string, extra: Partial<Pick<Toast, 'detail' | 'retry'>> = {}): number {
  if (toasts.some((x) => x.text === text && x.kind === kind)) return 0  // collapse duplicates
  const toast: Toast = { id: ++seq, kind, text, ...extra }
  toasts.push(toast)
  if (kind !== 'error') setTimeout(() => dismiss(toast.id), 3800)  // errors stay until closed
  return toast.id
}

/** Friendly text for an error plus the raw technical message as expandable details. */
export function describeError(e: unknown): { text: string; detail?: string } {
  const raw = e instanceof Error ? e.message : String(e)
  if (e instanceof ApiError) {
    if (raw.includes('needs_cookies')) return { text: t('err_needs_cookies'), detail: raw }
    if (e.status === 0 || raw === 'Failed to fetch') return { text: t('err_network'), detail: raw }
    if (e.status === 405 || e.status === 404 && raw === t('err_bad_response')) return { text: t('err_bad_response'), detail: `${e.status} ${raw}` }
    if (e.status === 401 && raw.includes('lan_token_required')) return { text: t('err_lan_token'), detail: raw }
    const llm = llmCode(raw)
    if (llm) return { text: jobErrorText(raw), detail: raw }
    if (e.status === 507) return { text: t('err_space'), detail: raw }
    if (e.status === 429) return { text: t('err_rate'), detail: raw }
    if (e.status >= 500) return { text: t('err_server'), detail: raw }
    return { text: raw }
  }
  if (e instanceof TypeError) return { text: t('err_network'), detail: raw }
  return { text: t('err_generic'), detail: raw }
}

/** The single error path: every failed action ends up here. */
export function toastError(e: unknown, retry?: () => void): void {
  if (e instanceof Error && e.name === 'AbortError') return  // superseded request, not an error
  const d = describeError(e)
  notify('error', d.text, { detail: d.detail, retry })
}

/**
 * Error path for background work (initial loads, refreshes, polling): never a toast. Connection problems are shown by the
 * header status and the inline banner; the data already on screen stays. Returns the friendly text for an inline note.
 */
export function quietError(e: unknown): string | undefined {
  if (e instanceof Error && e.name === 'AbortError') return undefined
  return describeError(e).text
}

/** Run an async action; failures become toasts (with retry), success optionally a toast. */
export async function guard<T>(fn: () => Promise<T>, success?: string): Promise<T | undefined> {
  try {
    const r = await fn()
    if (success) notify('success', success)
    return r
  } catch (e) {
    toastError(e, () => { void guard(fn, success) })
    return undefined
  }
}

const LLM_CODES = ['llm_missing_key', 'llm_unreachable', 'llm_timeout', 'llm_model_missing', 'llm_rate_limited', 'llm_bad_response', 'llm_error', 'no_transcript',
  'model_missing', 'model_checksum', 'model_network', 'model_download_failed', 'model_disk', 'model_url_blocked', 'model_busy', 'models_local_only',
  'builtin_runtime_missing', 'builtin_start_failed', 'builtin_start_timeout',
  'engine_missing', 'engine_crashed', 'engine_timeout', 'engine_failed', 'audio_decode_failed', 'disk_full']
/** Error code at the start of a "<code>: detail" message (API errors and failed job messages), if it is a known one. */
export function llmCode(message: string | undefined): string | null {
  const code = /^([a-z_]+)(?::|$)/.exec(message ?? '')?.[1]
  return code && LLM_CODES.includes(code) ? code : null
}
/** Persian/English text for a failed job message (falls back to the raw message). */
export function jobErrorText(message: string | undefined): string {
  const code = llmCode(message)
  if (code === 'model_missing') return t('err_model_missing').replace('{model}', /^model_missing:([a-z0-9.-]+)/.exec(message ?? '')?.[1] ?? '')
  if (code) return t('err_' + code)
  if ((message ?? '').startsWith('needs_cookies')) return t('err_needs_cookies')
  return message || t('err_generic')
}
