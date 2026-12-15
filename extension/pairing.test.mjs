// Run: node --test extension/pairing.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { pairingPort, redeem, pairFromPage, probeEngine, findEngine } from './oly.js'

const api = (store = {}) => ({
  runtime: { id: 'ext1' }, storage: { local: { set: async (v) => Object.assign(store, v) } },
  cookies: { getAll: async () => [{ domain: '.youtube.com', path: '/', secure: true, httpOnly: false, expirationDate: 1893456000, name: 'SID', value: 'v' }] },
})
const ok = (body, status = 200) => ({ ok: status < 400, status, json: async () => body })

test('only the pairing page on 127.0.0.1 gives a port', () => {
  assert.equal(pairingPort('http://127.0.0.1:4242/oly-pair'), 4242)
  for (const u of ['http://127.0.0.1:4242/', 'http://127.0.0.1:4242/oly-pair/x', 'https://127.0.0.1:4242/oly-pair', 'http://localhost:4242/oly-pair',
    'http://127.0.0.1.evil.example:4242/oly-pair', 'http://127.0.0.1/oly-pair', 'http://evil.example/oly-pair?x=http://127.0.0.1:1/oly-pair', '', undefined]) assert.equal(pairingPort(u), null, String(u))
})

test('redeem maps answers and rejects a server that is not Pisheyar', async () => {
  assert.equal(await redeem(async () => ok({ token: 't', app: 'oly' }), 1, 'c'), 't')
  await assert.rejects(redeem(async () => ok({ token: 't' }), 1, 'c'), /refused/)
  await assert.rejects(redeem(async () => ok({}, 403), 1, 'c'), /refused/)
  await assert.rejects(redeem(async () => ok({}, 429), 1, 'c'), /throttled/)
  await assert.rejects(redeem(async () => { throw new TypeError('x') }, 1, 'c'), /unreachable/)
})

test('pairFromPage takes the port from the sender, stores the token and sends cookies', async () => {
  const store = {}, calls = []
  const f = async (url, init) => { calls.push([url, init.headers['X-Pardeh-Token']]); return url.endsWith('/redeem') ? ok({ token: 'tok', app: 'oly' }) : ok({ count: 1 }) }
  const r = await pairFromPage(api(store), f, { id: 'ext1', url: 'http://127.0.0.1:4242/oly-pair' }, 'code')
  assert.deepEqual(r, { ok: true, sent: true })
  assert.deepEqual(store, { token: 'tok', port: 4242, preferred: 4242 })  // no /api/health in this fake: preferred falls back to the port
  assert.deepEqual(calls.map((c) => c[0]), ['http://127.0.0.1:4242/api/cookies/redeem', 'http://127.0.0.1:4242/api/cookies'])
  assert.equal(calls[1][1], 'tok')
})

test('pairFromPage refuses other senders and never calls the network', async () => {
  const f = async () => { throw new Error('must not be called') }
  for (const sender of [{ id: 'other', url: 'http://127.0.0.1:1/oly-pair' }, { id: 'ext1', url: 'https://evil.example/oly-pair' }, undefined]) {
    assert.deepEqual(await pairFromPage(api(), f, sender, 'c'), { ok: false, error: 'refused' })
  }
  assert.deepEqual(await pairFromPage(api(), f, { id: 'ext1', url: 'http://127.0.0.1:1/oly-pair' }, ''), { ok: false, error: 'refused' })
})

test('paired even when the cookie send fails afterwards', async () => {
  const f = async (url) => (url.endsWith('/redeem') ? ok({ token: 't', app: 'oly' }) : ok({}, 500))
  assert.deepEqual(await pairFromPage(api(), f, { id: 'ext1', url: 'http://127.0.0.1:9/oly-pair' }, 'c'), { ok: true, sent: false })
})

// An engine fake: only the listed ports answer, each reporting its stable preferred port.
const engines = (live) => async (url) => {
  const port = Number(new URL(url).port)
  if (!(port in live)) throw new Error('refused')
  return ok({ status: 'ok', version: '1', port, preferred_port: live[port] })
}

test('pairing remembers the stable preferred port reported by /api/health', async () => {
  const store = {}
  const f = async (url, init) => url.endsWith('/api/health') ? engines({ 4242: 4000 })(url) : url.endsWith('/redeem') ? ok({ token: 'tok', app: 'oly' }) : ok({ count: 1 })
  await pairFromPage(api(store), f, { id: 'ext1', url: 'http://127.0.0.1:4242/oly-pair' }, 'code')
  assert.deepEqual(store, { token: 'tok', port: 4242, preferred: 4000 })
})

test('probeEngine ignores anything that is not an Pisheyar engine', async () => {
  assert.equal(await probeEngine(async () => ok({ hello: 1 }), 5000), null)
  assert.equal(await probeEngine(async () => ok({}, 500), 5000), null)
  assert.equal(await probeEngine(engines({}), 5000), null)
  assert.equal(await probeEngine(engines({ 5000: 5000 }), 0), null)
  assert.deepEqual(await probeEngine(engines({ 5000: 4000 }), 5000), { port: 5000, preferred: 4000 })
})

test('findEngine keeps the stored port while it answers', async () => {
  const store = {}
  const r = await findEngine(api(store), engines({ 4242: 4000, 4000: 4000 }), { port: 4242, preferred: 4000 })
  assert.deepEqual(r, { port: 4242, preferred: 4000 })
  assert.deepEqual(store, {})  // nothing changed, nothing written
})

test('findEngine reconnects on the preferred port after a restart and stores it', async () => {
  const store = {}
  const r = await findEngine(api(store), engines({ 4000: 4000 }), { port: 4242, preferred: 4000 })
  assert.deepEqual(r, { port: 4000, preferred: 4000 })
  assert.deepEqual(store, { port: 4000, preferred: 4000 })
})

test('findEngine gives null when neither port answers', async () => {
  assert.equal(await findEngine(api({}), engines({}), { port: 4242, preferred: 4000 }), null)
  assert.equal(await findEngine(api({}), engines({}), { port: 4242 }), null)
})
