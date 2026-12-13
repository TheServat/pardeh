import { describe as suite, expect, it } from 'vitest'
import { aggregate, describe, latestJob, monotonic } from './progress'
import type { Job } from '../types'

const job = (o: Partial<Job> & { video_id?: number }): Job => ({
  id: 1, kind: 'transcribe', lane: 'gpu', status: 'running', progress: 0, message: '', title: '', attempts: 1, dedupe_key: 'k',
  payload: { video_id: o.video_id ?? 5 }, ...o,
} as Job)

suite('describe', () => {
  it('idle without a job or when cancelled', () => {
    expect(describe(undefined).state).toBe('idle')
    expect(describe(job({ status: 'cancelled' })).state).toBe('idle')
  })
  it('is indeterminate while the real value is unknown and determinate afterwards', () => {
    expect(describe(job({ progress: 0, message: 'preparing' }))).toMatchObject({ state: 'running', pct: null, stage: 'stage_extracting' })
    expect(describe(job({ progress: 0.426, message: 'transcribing' }))).toMatchObject({ pct: 43, stage: 'stage_transcribing' })
  })
  it('maps translation batches and download speed', () => {
    expect(describe(job({ kind: 'translate', progress: 0.3, message: 'batch 3/10' }))).toMatchObject({ pct: 30, stage: 'stage_translating', detail: '3/10' })
    expect(describe(job({ kind: 'download', progress: 0.5, message: '2.1MiB/s' }))).toMatchObject({ stage: 'stage_downloading', detail: '2.1MiB/s' })
  })
  it('maps model loading and sentence progress', () => {
    expect(describe(job({ message: 'loading model' })).stage).toBe('stage_loadingModel')
    expect(describe(job({ kind: 'translate', progress: 0.5, message: 'sentence 5/10' }))).toMatchObject({ stage: 'stage_sentences', detail: '5/10', pct: 50 })
  })
  it('maps queued, done and failed', () => {
    expect(describe(job({ status: 'queued' })).stage).toBe('stage_queued')
    expect(describe(job({ status: 'done' }))).toMatchObject({ state: 'done', pct: 100 })
    expect(describe(job({ status: 'failed', message: 'boom' }))).toMatchObject({ state: 'failed', error: 'boom' })
  })
})

suite('latestJob', () => {
  it('picks the newest job for the same video and kind only', () => {
    const jobs = [job({ id: 1 }), job({ id: 3 }), job({ id: 4, kind: 'translate' }), job({ id: 5, video_id: 9 })]
    expect(latestJob(jobs, 5, 'transcribe')?.id).toBe(3)
    expect(latestJob(jobs, 7, 'transcribe')).toBeUndefined()
  })
})

suite('monotonic', () => {
  it('never moves backwards within the same job attempt but resets for a new one', () => {
    let s = monotonic(null, 'a', 40)
    s = monotonic(s as { key: string; pct: number }, 'a', 35)
    expect(s.pct).toBe(40)
    expect(monotonic(s as { key: string; pct: number }, 'a', null).pct).toBe(40)
    expect(monotonic(s as { key: string; pct: number }, 'b', 10).pct).toBe(10)
  })
})

suite('aggregate', () => {
  it('reports n/m and mean progress for playlist actions', () => {
    const a = aggregate([job({ id: 1, status: 'done' }), job({ id: 2, progress: 0.5 }), job({ id: 3, status: 'queued' }), job({ id: 4, status: 'queued' })])
    expect(a).toMatchObject({ state: 'running', detail: '1/4', pct: 38, done: 1, total: 4 })
  })
  it('turns failed only when nothing is active, and done when all finished', () => {
    expect(aggregate([job({ status: 'done' }), job({ id: 2, status: 'failed', message: 'x' })]).state).toBe('failed')
    expect(aggregate([job({ status: 'done' }), job({ id: 2, status: 'done' })]).state).toBe('done')
    expect(aggregate([]).state).toBe('idle')
  })
})
