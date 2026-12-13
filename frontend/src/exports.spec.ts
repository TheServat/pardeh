import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { describe, expect, it, vi } from 'vitest'
import { download, latestExportJob, useExport } from './exports'
import { learningApi } from './learningApi'
import { jobs } from './stores'
import type { Job } from './types'

const job = (id: number, kind: string, status: Job['status'], video_id?: number): Job =>
  ({ id, kind, lane: 'media', status, progress: 0.5, message: '', title: '', attempts: 1, dedupe_key: '', payload: video_id ? { video_id } : {} }) as unknown as Job

describe('latestExportJob', () => {
  it('picks the newest job of the kind, per video when asked', () => {
    const all = [job(1, 'export_mp3', 'done', 5), job(2, 'export_mp3', 'running', 6), job(3, 'export_anki', 'done'), job(4, 'export_mp3', 'queued', 5)]
    expect(latestExportJob(all, 'mp3', 5)?.id).toBe(4)
    expect(latestExportJob(all, 'mp3')?.id).toBe(4)
    expect(latestExportJob(all, 'anki')?.id).toBe(3)
    expect(latestExportJob(all, 'mkv')).toBeUndefined()
  })
})

describe('useExport', () => {
  const mountIt = () => mount(defineComponent({ setup() { const e = useExport('anki'); return () => h('button', { onClick: e.start }, e.progress.value.state) } }))
  it('downloads once when the job started here finishes, and never for old jobs', async () => {
    jobs.clear(); jobs.set(1, job(1, 'export_anki', 'done'))  // finished earlier: no surprise download
    const start = vi.spyOn(learningApi, 'exportAnki').mockResolvedValue({})
    const link = vi.spyOn(learningApi, 'exportLink').mockResolvedValue('/api/files/abc')
    const w = mountIt()
    await w.find('button').trigger('click')
    jobs.set(2, job(2, 'export_anki', 'queued')); await flushPromises()
    jobs.set(2, job(2, 'export_anki', 'running')); await flushPromises()
    expect(link).not.toHaveBeenCalled()
    jobs.set(2, job(2, 'export_anki', 'done')); await flushPromises()
    expect(start).toHaveBeenCalledTimes(1); expect(link).toHaveBeenCalledWith('anki', undefined)
    jobs.set(3, job(3, 'export_anki', 'done')); await flushPromises()
    expect(link).toHaveBeenCalledTimes(1)
    w.unmount(); jobs.clear()
  })
  it('download() clicks a hidden link', () => {
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    download('/api/files/x')
    expect(click).toHaveBeenCalled()
    expect(document.querySelector('a[href="/api/files/x"]')).toBeNull()
  })
})
