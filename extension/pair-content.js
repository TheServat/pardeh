// Runs only on http://127.0.0.1:<port>/oly-pair (see manifest). Relays the one-time code from that page to the
// extension and the answer back. The page and this script share only window messages; origin and source are checked.
window.addEventListener('message', (e) => {
  if (e.source !== window || e.origin !== location.origin || !e.data || e.data.oly !== 'pair' || typeof e.data.code !== 'string') return
  const api = globalThis.browser ?? globalThis.chrome
  api.runtime.sendMessage({ type: 'oly-pair', code: e.data.code }).then(
    (r) => window.postMessage({ oly: 'paired', ok: !!r?.ok, sent: !!r?.sent, error: r?.error }, location.origin),
    () => window.postMessage({ oly: 'paired', ok: false, error: 'extension' }, location.origin),
  )
})
