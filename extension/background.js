import { pairFromPage } from './oly.js'

const api = globalThis.browser ?? globalThis.chrome
const inflight = new Map()  // code -> promise: the page offers a code several times, it is redeemed once

api.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.type !== 'oly-pair') return false
  const key = String(msg.code)
  if (!inflight.has(key)) inflight.set(key, pairFromPage(api, fetch, sender, msg.code).finally(() => setTimeout(() => inflight.delete(key), 60000)))
  inflight.get(key).then(sendResponse)
  return true  // answer asynchronously
})
