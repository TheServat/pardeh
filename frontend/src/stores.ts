import { reactive, ref } from 'vue'
import { api } from './api'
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
  const prev = jobs.get(job.id)
  jobs.set(job.id, job)
  const was = prev?.status
  if (job.status === 'done' && was !== 'done') listeners.forEach((f) => f())
}

export function connectJobs(): void {
  if (source) return
  const open = () => {
    source = new EventSource('/api/events')
    source.onopen = () => { jobsConnected.value = true }
    source.onmessage = (m) => {
      const ev = JSON.parse(m.data)
      if (ev.type === 'snapshot') { jobs.clear(); (ev.jobs as Job[]).forEach(apply) }
      else if (ev.type === 'job') apply(ev.job)
      else if (ev.type === 'cleared') { for (const [id, j] of jobs) if (['done', 'failed', 'cancelled'].includes(j.status)) jobs.delete(id) }
    }
    source.onerror = () => { jobsConnected.value = false }  // EventSource reconnects by itself; snapshot resyncs state
  }
  open()
  void api.jobs().then((l) => l.forEach((j) => { if (!jobs.has(j.id)) jobs.set(j.id, j) })).catch(() => undefined)
}

export const activeJobs = () => [...jobs.values()].filter((j) => j.status === 'queued' || j.status === 'running')
