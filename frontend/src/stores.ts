import { computed, reactive, ref } from 'vue'
import { api } from './api'
import { reportBackendFail, reportInternetFault, reportInternetOk, reportBackendOk, retryNow } from './lib/connection'
import { aggregate, describe, latestJob, type JobKind } from './lib/progress'
import type { Job } from './types'

/** Live job list fed by the SSE stream; ignores out-of-order events by comparing updated state ids. */
export const jobs = reactive(new Map<number, Job>())
export const jobsConnected = ref(false)
let source: EventSource | null = null
const listeners = new Set<() => void>()

/** Called when a job finishes so views can refresh their data. */
export function onJobFinished(fn: () => void): () => void {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

function apply(job: Job): void {
  if (job.kind === 'hubsync') return  // the Hub sync is background work with its own status line in Settings, not a job to show
  if (job.status === 'failed' && job.message?.includes('timeout')) reportInternetFault()  // an online-only job could not reach its service
  else if (job.status === 'done' && (job.kind === 'download' || job.kind === 'resolve')) reportInternetOk()
  const prev = jobs.get(job.id)
  jobs.set(job.id, job)
  const was = prev?.status
  if (job.status === 'done' && was !== 'done') listeners.forEach((f) => f())
}

export function connectJobs(): void {
  if (source) return
  const open = () => {
    source = new EventSource('/api/events')
    source.onopen = () => { jobsConnected.value = true; reportBackendOk() }
    source.onmessage = (m) => {
      const ev = JSON.parse(m.data)
      if (ev.type === 'snapshot') { jobs.clear(); (ev.jobs as Job[]).forEach(apply) }
      else if (ev.type === 'job') apply(ev.job)
      else if (ev.type === 'cleared') { for (const [id, j] of jobs) if (['done', 'failed', 'cancelled'].includes(j.status)) jobs.delete(id) }
    }
    source.onerror = () => {
      jobsConnected.value = false; reportBackendFail(); retryNow()  // EventSource reconnects by itself; the probe confirms the engine state
      if (source?.readyState === EventSource.CLOSED) { source = null; window.setTimeout(open, 5000) }  // closed for good (proxy, restart): reopen calmly
    }
  }
  open()
  void api.jobs().then((l) => l.forEach((j) => { if (j.kind !== 'hubsync' && !jobs.has(j.id)) jobs.set(j.id, j) })).catch(() => undefined)
}

export const activeJobs = () => [...jobs.values()].filter((j) => j.status === 'queued' || j.status === 'running')

/** Live progress of the latest job for (video, kind); every view using it updates from the same SSE stream. */
export const useJob = (videoId: () => number, kind: JobKind) => computed(() => describe(latestJob(jobs.values(), videoId(), kind)))

/** Aggregate of the latest `kind` job of each listed video (playlist-wide actions). */
export const useJobs = (ids: () => number[], kind: JobKind) => computed(() => {
  const list: Job[] = []
  for (const id of ids()) { const j = latestJob(jobs.values(), id, kind); if (j && j.status !== 'cancelled') list.push(j) }
  return aggregate(list)
})
