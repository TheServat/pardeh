import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, CLIENT_HEADER } from './api'

afterEach(() => vi.unstubAllGlobals())

describe('CSRF client header', () => {
  const stub = () => { const f = vi.fn(async () => new Response(null, { status: 204 })); vi.stubGlobal('fetch', f); return f }
  const headersOf = (f: ReturnType<typeof stub>) => (f.mock.calls[0] as unknown as [string, RequestInit])[1].headers as Record<string, string>

  it('sends X-Oly-Client on writes with and without a body', async () => {
    const f = stub()
    await api.setWatched(1, true)
    expect(headersOf(f)).toMatchObject({ ...CLIENT_HEADER, 'Content-Type': 'application/json' })
    f.mockClear()
    await api.deleteVideo(1)
    expect(headersOf(f)).toMatchObject(CLIENT_HEADER)
  })
  it('sends it on the multipart upload too', async () => {
    const f = vi.fn(async () => new Response(JSON.stringify({ id: 1 }), { status: 200 })); vi.stubGlobal('fetch', f)
    await api.upload(new File(['x'], 'a.mp4'))
    expect(headersOf(f as unknown as ReturnType<typeof stub>)).toMatchObject(CLIENT_HEADER)
  })
})
