import { describe, expect, it } from 'vitest'
import { anyDownloading, errorKey, formatEta, formatSpeed, installedStt, missingModelId, progressOf } from './localModels'
import type { LocalModel } from '../types'

const M = (over: Partial<LocalModel> = {}): LocalModel => ({
  id: 'x', role: 'stt', name: 'X', languages: ['*'], size: 100, ram_mb: 1000, licence: 'MIT', licence_url: 'https://l', source_url: 'https://s', notice: '', attribution: '', optional: false,
  fits: true, recommended: false, state: 'not_installed', bytes_done: 0, bytes_total: 100, speed_bps: 0, eta_s: null, error: null, ...over,
})

describe('local model helpers', () => {
  it('progress is clamped and safe with an unknown total', () => {
    expect(progressOf({ bytes_done: 50, bytes_total: 200 })).toBe(0.25)
    expect(progressOf({ bytes_done: 500, bytes_total: 200 })).toBe(1)
    expect(progressOf({ bytes_done: 5, bytes_total: 0 })).toBe(0)
  })
  it('formats speed and eta', () => {
    expect(formatSpeed(0)).toBe('')
    expect(formatSpeed(5 * 1024 * 1024)).toBe('5.0 MB/s')
    expect(formatEta(null)).toBe('')
    expect(formatEta(65)).toBe('1:05')
    expect(formatEta(3725)).toBe('1:02:05')
  })
  it('polls only while something downloads', () => {
    expect(anyDownloading([M(), M({ state: 'installed' })])).toBe(false)
    expect(anyDownloading([M(), M({ state: 'downloading' })])).toBe(true)
  })
  it('lists installed speech models only', () => {
    const l = [M({ id: 'a', state: 'installed' }), M({ id: 'b' }), M({ id: 'c', role: 'translate', state: 'installed' })]
    expect(installedStt(l).map((m) => m.id)).toEqual(['a'])
  })
  it('maps error codes and parses a missing-model message', () => {
    expect(errorKey('model_checksum')).toBe('err_model_checksum')
    expect(errorKey('weird')).toBe('err_model_download_failed')
    expect(errorKey(null)).toBe('err_model_download_failed')
    expect(missingModelId('model_missing:nava-fa')).toBe('nava-fa')
    expect(missingModelId('needs_cookies')).toBeNull()
    expect(missingModelId(undefined)).toBeNull()
  })
})
