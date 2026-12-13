import { describe, expect, it, vi } from 'vitest'
import { createModelLoader, effectiveTaskModel, fmtCost, fmtCtx, fmtPrice, setTaskModel } from './modelList'
import type { ModelList, Settings } from '../types'

const base = {
  translation_provider: 'openrouter', openrouter_model: 'x/legacy', gemini_model: 'g-old', ollama_model: 'llama', summary_ollama_model: 'sum-llama',
  polish_provider: 'ollama', summary_provider: 'gemini', task_models: {},
} as unknown as Settings

describe('effectiveTaskModel', () => {
  it('derives each task from the legacy single-model settings', () => {
    expect(effectiveTaskModel(base, 'translate')).toEqual({ provider: 'openrouter', model: 'x/legacy' })
    expect(effectiveTaskModel(base, 'polish')).toEqual({ provider: 'ollama', model: 'llama' })
    expect(effectiveTaskModel(base, 'lookup')).toEqual({ provider: 'ollama', model: 'llama' })
    expect(effectiveTaskModel(base, 'summary')).toEqual({ provider: 'gemini', model: 'g-old' })
    expect(effectiveTaskModel({ ...base, summary_provider: 'ollama' }, 'chapters')).toEqual({ provider: 'ollama', model: 'sum-llama' })
  })
  it('prefers its own entry and falls back to the provider default when the model is empty', () => {
    const s = { ...base, task_models: { summary: { provider: 'openrouter', model: 'google/gemini-3.8-flash' }, chapters: { provider: 'openrouter', model: '' } } } as Settings
    expect(effectiveTaskModel(s, 'summary').model).toBe('google/gemini-3.8-flash')
    expect(effectiveTaskModel(s, 'chapters').model).toBe('x/legacy')
  })
  it('setTaskModel writes the entry and keeps the legacy provider fields in sync', () => {
    const s = { ...base } as Settings
    setTaskModel(s, 'translate', { provider: 'google', model: 'ignored' })
    expect(s.translation_provider).toBe('google'); expect(s.task_models.translate).toEqual({ provider: 'google', model: '' })
    setTaskModel(s, 'polish', { provider: 'gemini', model: 'm' })
    expect(s.polish_provider).toBe('gemini'); expect(s.task_models.translate).toBeTruthy()
  })
})

describe('formatting', () => {
  it('formats prices, context and cost', () => {
    expect(fmtPrice(0.1, 0.5)).toBe('$0.10 / $0.50'); expect(fmtPrice(null, null)).toBe('')
    expect(fmtCtx(200000)).toBe('200k'); expect(fmtCtx(1_048_576)).toBe('1M'); expect(fmtCtx(null)).toBe('')
    expect(fmtCost(0.0077, 'free')).toBe('≈ $0.0077'); expect(fmtCost(0.01815, 'free')).toBe('≈ $0.018')
    expect(fmtCost(0, 'free')).toBe('free'); expect(fmtCost(null, 'free')).toBe(''); expect(fmtCost(0.0001, 'free')).toBe('≈ <$0.001')
    expect(fmtCost(1.5, 'free')).toBe('≈ $1.5')
  })
})

const list = (id: string): ModelList => ({ provider: 'openrouter', task: 'summary', source: 'live', models: [{ id } as never], recommendation: null })
describe('createModelLoader', () => {
  it('drops a late response that was superseded and aborts the old request', async () => {
    const resolvers: Array<(l: ModelList) => void> = []; const signals: AbortSignal[] = []
    const loader = createModelLoader((_p, _t, signal) => { signals.push(signal); return new Promise((r) => resolvers.push(r)) })
    const first = loader.load('openrouter', 'summary'); const second = loader.load('gemini', 'summary')
    expect(signals[0].aborted).toBe(true)
    resolvers[1](list('new')); resolvers[0](list('old'))
    expect(await first).toBeNull(); expect((await second)?.models[0].id).toBe('new')
  })
  it('treats an abort error as null, rethrows real errors and caches per provider and task', async () => {
    const f = vi.fn().mockResolvedValue(list('a'))
    const loader = createModelLoader(f)
    await loader.load('openrouter', 'summary'); await loader.load('openrouter', 'summary')
    expect(f).toHaveBeenCalledTimes(1)
    await loader.load('openrouter', 'chapters'); expect(f).toHaveBeenCalledTimes(2)
    const bad = createModelLoader(() => Promise.reject(new Error('boom')))
    await expect(bad.load('gemini', 'lookup')).rejects.toThrow('boom')
    const aborted = createModelLoader(() => Promise.reject(Object.assign(new Error('x'), { name: 'AbortError' })))
    expect(await aborted.load('gemini', 'lookup')).toBeNull()
  })
  it('abort() makes an in-flight answer irrelevant', async () => {
    let res!: (l: ModelList) => void
    const loader = createModelLoader(() => new Promise((r) => { res = r }))
    const p = loader.load('ollama', 'summary'); loader.abort(); res(list('z'))
    expect(await p).toBeNull()
  })
})
