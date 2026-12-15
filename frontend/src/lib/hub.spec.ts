import { describe, expect, it } from 'vitest'
import type { CommunityInfo, CommunityRevision, HubStatus } from '../types'
import { hubErrorKey, initialRevision, missingLocally, modelLabel, pickerLangs, relativeTime, sortRevisions, starsLabel, syncLine } from './hub'

const R = (over: Partial<CommunityRevision> = {}): CommunityRevision => ({
  id: 1, parent_id: null, author: 'Ali', stars_average: 4, stars_count: 3, score: 0.5, is_default: false, size: 100, meta: null, created_at: null, ...over,
})
const sync = (over: Partial<HubStatus['sync']> = {}): HubStatus['sync'] => ({ enabled: true, state: 'idle', last_sync_at: 100, pending: 0, error: null, quota: null, ...over })

describe('hub helpers', () => {
  it('maps backend error codes to message keys and never to raw text', () => {
    expect(hubErrorKey('hub_quota')).toBe('hub_err_quota')
    expect(hubErrorKey('something_new')).toBe('hub_err_generic')
    expect(hubErrorKey(null)).toBe('')
  })
  it('formats relative time in both languages', () => {
    expect(relativeTime(1000, 1010, 'en')).toBe('now')
    expect(relativeTime(1000 - 180, 1000, 'en')).toBe('3 minutes ago')
    expect(relativeTime(1000 - 7200, 1000, 'en')).toBe('2 hours ago')
    expect(relativeTime(1000 - 3 * 86400, 1000, 'en')).toBe('3 days ago')
    expect(relativeTime(1000 - 180, 1000, 'fa')).toMatch(/۳|3/)
  })
  it('chooses the sync status line by priority', () => {
    expect(syncLine(sync({ enabled: false }))).toBe('hub_st_disabled')
    expect(syncLine(sync({ state: 'syncing' }))).toBe('hub_st_syncing')
    expect(syncLine(sync({ state: 'offline' }))).toBe('hub_st_offline')
    expect(syncLine(sync({ state: 'error', error: 'hub_auth' }))).toBe('hub_st_error')
    expect(syncLine(sync())).toBe('hub_st_synced')
    expect(syncLine(sync({ last_sync_at: null }))).toBe('hub_st_never')
  })
  it('sorts the default first, then by score, and preselects the remembered pick or the default', () => {
    const a = R({ id: 1, score: 0.9 }); const b = R({ id: 2, is_default: true, score: 0.4 }); const c = R({ id: 3, score: 0.95 })
    expect(sortRevisions([a, b, c]).map((r) => r.id)).toEqual([2, 3, 1])
    expect(initialRevision({ revisions: [a, b, c], selected_revision_id: null, has_local: false })).toBe(2)
    expect(initialRevision({ revisions: [a, b, c], selected_revision_id: 3, has_local: false })).toBe(3)
    expect(initialRevision({ revisions: [a, b, c], selected_revision_id: 99, has_local: false })).toBe(2)  // a stale pick falls back
    expect(initialRevision({ revisions: [], selected_revision_id: null, has_local: false })).toBeNull()
  })
  it('labels models and stars', () => {
    expect(modelLabel(R({ meta: { model: 'gemini-2.5', provider: 'gemini' } }))).toBe('gemini-2.5 (gemini)')
    expect(modelLabel(R({ meta: { model: 'x', provider: 'x' } }))).toBe('x')
    expect(modelLabel(R())).toBe('')
    expect(starsLabel(R())).toBe('4.0 (3)'); expect(starsLabel(R({ stars_count: 0, stars_average: null }))).toBe('–')
  })
  it('lists picker languages with the locally missing one first', () => {
    const info: CommunityInfo = { available: true, reason: null, tracks: {
      en: { revisions: [R()], selected_revision_id: null, has_local: true }, fa: { revisions: [R({ id: 2 })], selected_revision_id: null, has_local: false } } }
    expect(pickerLangs(info)).toEqual(['fa', 'en']); expect(missingLocally(info)).toBe(true)
    info.tracks.fa!.has_local = true; expect(missingLocally(info)).toBe(false)
    expect(missingLocally({ available: false, reason: 'offline', tracks: {} })).toBe(false)
  })
})
