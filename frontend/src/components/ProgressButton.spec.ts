import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ProgressButton from './ProgressButton.vue'
import type { Progress } from '../lib/progress'

const P = (o: Partial<Progress>): Progress => ({ state: 'idle', pct: null, stage: '', detail: '', ...o })

describe('ProgressButton', () => {
  it('emits start when idle and is inert while busy (no duplicate jobs)', async () => {
    const w = mount(ProgressButton, { props: { label: 'Go', progress: P({}) } })
    await w.find('.pb-main').trigger('click')
    expect(w.emitted('start')).toHaveLength(1)
    await w.setProps({ progress: P({ state: 'running', pct: 40, stage: 'stage_transcribing', jobId: 1 }) })
    await w.find('.pb-main').trigger('click')
    expect(w.emitted('start')).toHaveLength(1)
    expect(w.text()).toContain('40%')
    expect(w.find('.pb-x').exists()).toBe(true)
  })
  it('is indeterminate when the real value is unknown', async () => {
    const w = mount(ProgressButton, { props: { label: 'Go', progress: P({ state: 'running', pct: null, stage: 'stage_extracting', jobId: 2 }) } })
    expect(w.classes()).toContain('indeterminate')
  })
  it('never shows a lower percentage than before within one job', async () => {
    const w = mount(ProgressButton, { props: { label: 'Go', progress: P({ state: 'running', pct: 60, jobId: 3, stage: 'stage_transcribing' }) } })
    await w.setProps({ progress: P({ state: 'running', pct: 50, jobId: 3, stage: 'stage_transcribing' }) })
    expect(w.text()).toContain('60%')
  })
  it('celebrates on completion and shows the retry state on failure', async () => {
    const w = mount(ProgressButton, { props: { label: 'Go', progress: P({ state: 'running', pct: 90, jobId: 4 }) } })
    await w.setProps({ progress: P({ state: 'done', pct: 100, jobId: 4 }) })
    expect(w.attributes('data-state')).toBe('done')
    await w.setProps({ progress: P({ state: 'failed', jobId: 5, error: 'boom' }) })
    expect(w.attributes('data-state')).toBe('failed')
    expect(w.attributes('title')).toBe('boom')
  })
  it('does not celebrate for a job that was already finished before mounting', () => {
    const w = mount(ProgressButton, { props: { label: 'Go', progress: P({ state: 'done', pct: 100, jobId: 9 }) } })
    expect(w.attributes('data-state')).toBe('idle')
  })
})
