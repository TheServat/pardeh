import { describe, expect, it } from 'vitest'
import { clampTime, controlsVisible, hoverTime, IDLE_MS, percent, resumePercent } from './playerLogic'
import { categoryShelves, continueWatching, humanDuration } from './shelves'
import type { Video } from '../types'

const v = (o: Partial<Video>): Video => ({ id: 1, title: 't', duration: 100, source_url: null, youtube_id: null, status: 'ready', position: 0,
  created_at: '', categories: [], tags: [], subtitles: [], has_thumb: false, playable: true, ...o })

describe('controlsVisible', () => {
  const base = { paused: false, menuOpen: false, lastActivity: 1000, now: 1000 }
  it('hides after idle only while playing with no menu', () => {
    expect(controlsVisible({ ...base, now: 1000 + IDLE_MS - 1 })).toBe(true)
    expect(controlsVisible({ ...base, now: 1000 + IDLE_MS })).toBe(false)
    expect(controlsVisible({ ...base, now: 99999, paused: true })).toBe(true)
    expect(controlsVisible({ ...base, now: 99999, menuOpen: true })).toBe(true)
  })
})

describe('scrubber maths', () => {
  it('maps pointer to time and clamps', () => {
    expect(hoverTime(150, 100, 200, 60)).toBe(15)
    expect(hoverTime(0, 100, 200, 60)).toBe(0)
    expect(hoverTime(999, 100, 200, 60)).toBe(60)
    expect(hoverTime(5, 0, 0, 60)).toBe(0)
  })
  it('percent / clampTime', () => {
    expect(percent(50, 200)).toBe(25)
    expect(percent(5, 0)).toBe(0)
    expect(clampTime(-4, 10)).toBe(0)
    expect(clampTime(40, 10)).toBe(10)
  })
  it('resume percent ignores unstarted and finished videos', () => {
    expect(resumePercent(2, 100)).toBe(0)
    expect(resumePercent(50, 100)).toBe(50)
    expect(resumePercent(95, 100)).toBe(0)
  })
})

describe('shelves', () => {
  it('continue watching lists only started, unfinished, playable videos', () => {
    const list = [v({ id: 1, position: 30 }), v({ id: 2, position: 0 }), v({ id: 3, position: 99 }), v({ id: 4, position: 30, playable: false })]
    expect(continueWatching(list).map((x) => x.id)).toEqual([1])
  })
  it('groups by category, biggest first, skipping unplayable', () => {
    const list = [v({ id: 1, categories: ['A'] }), v({ id: 2, categories: ['B', 'A'] }), v({ id: 3, categories: ['B'], playable: false })]
    expect(categoryShelves(list).map((s) => [s.title, s.videos.length])).toEqual([['A', 2], ['B', 1]])
  })
  it('formats durations', () => {
    expect(humanDuration(7500, 'h', 'm')).toBe('2 h 5 m')
    expect(humanDuration(20, 'h', 'm')).toBe('1 m')
  })
})
