import type { LlmProvider, ModelList, Settings, TaskModel } from '../types'

export const TASKS = ['translate', 'polish', 'summary', 'chapters', 'lookup'] as const
export type TaskName = (typeof TASKS)[number]
export type TaskProvider = TaskModel['provider']

/**
 * The provider + model a task uses right now: its own entry, else the legacy single-model settings.
 * Mirrors Settings.model_for on the backend, so the UI shows what the server would use.
 */
export function effectiveTaskModel(s: Settings, task: TaskName): TaskModel {
  const own = s.task_models?.[task]
  const summary = task === 'summary' || task === 'chapters'
  const legacy = (p: TaskProvider): string => {
    if (p === 'ollama') return (summary ? s.summary_ollama_model : '') || s.ollama_model
    return p === 'openrouter' ? s.openrouter_model : p === 'gemini' ? s.gemini_model : ''
  }
  if (own) return { provider: own.provider, model: own.model || legacy(own.provider) }
  const provider: TaskProvider = task === 'translate' ? s.translation_provider : summary ? s.summary_provider : s.polish_provider
  return { provider, model: legacy(provider) }
}

/** Write a task's choice into the shared settings object (keeps the legacy provider fields in sync). */
export function setTaskModel(s: Settings, task: TaskName, value: TaskModel): void {
  s.task_models = { ...(s.task_models ?? {}), [task]: { provider: value.provider, model: value.provider === 'google' || value.provider === 'builtin' ? '' : value.model } }
  if (task === 'translate') s.translation_provider = value.provider
  if (task === 'polish' && value.provider !== 'google') s.polish_provider = value.provider as LlmProvider
  if (task === 'summary' && value.provider !== 'google') s.summary_provider = value.provider as LlmProvider
}

const usd = (n: number): string => (n >= 1 ? String(Number(n.toFixed(2))) : String(Number(n.toPrecision(2))))

/** "$0.10 / $0.50" per 1M tokens; empty when the provider gives no prices. */
export function fmtPrice(inp: number | null, out: number | null): string {
  return inp == null || out == null ? '' : `$${inp.toFixed(2)} / $${out.toFixed(2)}`
}

export function fmtCtx(ctx: number | null): string {
  if (!ctx) return ''
  return ctx >= 1_000_000 ? `${+(ctx / 1_000_000).toFixed(1)}M` : ctx >= 1000 ? `${Math.round(ctx / 1000)}k` : String(ctx)
}

/** Estimated cost of one 30-minute video: "≈ $0.008", `free` for zero, empty when unknown. */
export function fmtCost(cost: number | null, free: string): string {
  if (cost == null) return ''
  if (cost === 0) return free
  return cost < 0.001 ? '≈ <$0.001' : `≈ $${usd(cost)}`
}

type Fetcher = (provider: LlmProvider, task: TaskName, signal: AbortSignal) => Promise<ModelList>

/**
 * Abortable loader for model lists. Starting a new load aborts the previous request, and any response that is not
 * from the latest call resolves to null, so a late answer can never overwrite a newer one.
 */
export function createModelLoader(fetcher: Fetcher) {
  let seq = 0
  let ctl: AbortController | null = null
  const cache = new Map<string, { at: number; list: ModelList }>()
  const TTL = 60_000
  const cancel = (): void => { if (ctl) ctl.abort(); ctl = null }
  return {
    async load(provider: LlmProvider, task: TaskName): Promise<ModelList | null> {
      const key = `${provider}:${task}`
      const hit = cache.get(key)
      cancel()
      const mine = ++seq
      if (hit && Date.now() - hit.at < TTL) return hit.list
      const c = new AbortController()
      ctl = c
      try {
        const list = await fetcher(provider, task, c.signal)
        if (mine !== seq) return null
        cache.set(key, { at: Date.now(), list })
        return list
      } catch (e) {
        if (mine !== seq || (e as Error).name === 'AbortError') return null
        throw e
      }
    },
    abort(): void { seq++; cancel() },
  }
}
