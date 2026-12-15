// Bale sign-in page: QR code (desktop only), and polling of this browser's own request.
// Phones (and Android Custom Tabs) open the Bale app straight from the button, so no QR is shown there.
// The page polls again at once when it becomes visible (the user comes back from the messenger app) or is restored
// from the back-forward cache, and it keeps its deadline in wall-clock time so a suspended tab still expires correctly.
// Without JavaScript the button still opens Bale, but the page cannot continue by itself.
(() => {
  const box = document.getElementById('messenger-wait')
  if (!box) return
  const state = document.getElementById('state')
  const phone = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || (matchMedia('(pointer: coarse)').matches && matchMedia('(max-width: 900px)').matches)
  const qrBox = document.getElementById('qr-box')
  const open = document.getElementById('open-link')
  if (phone) {
    if (qrBox) qrBox.hidden = true
  } else {
    if (open) { open.target = '_blank'; open.rel = 'noopener' }
    const qr = document.getElementById('qr')
    if (window.qrcode && qr) {
      const q = window.qrcode(0, 'M')
      q.addData(qr.dataset.link)
      q.make()
      qr.innerHTML = q.createSvgTag({ cellSize: 4, margin: 2, scalable: true })
    } else if (qrBox) qrBox.hidden = true
  }
  const errors = JSON.parse(box.dataset.errors || '{}')
  const deadline = Date.now() + Number(box.dataset.expires) * 1000 + 15000
  let stopped = false
  let ctl = null
  let timer = null
  const stop = (text) => {
    stopped = true
    clearTimeout(timer)
    if (ctl) ctl.abort()
    state.textContent = text
    state.classList.add('err')
    document.getElementById('retry').hidden = false
  }
  const tick = async () => {
    clearTimeout(timer)
    if (stopped) return
    if (Date.now() > deadline) return stop(box.dataset.expired)
    if (ctl) ctl.abort()          // only the newest poll may change the page: a late older answer is dropped
    const mine = ctl = new AbortController()
    try {
      const r = await fetch(box.dataset.statusUrl, { headers: { Accept: 'application/json' }, credentials: 'same-origin', cache: 'no-store', signal: mine.signal })
      const s = r.ok ? await r.json() : { status: 'pending' }
      if (stopped || mine !== ctl) return
      if (s.status === 'confirmed') { stopped = true; document.getElementById('complete').submit(); return }
      if (s.status === 'expired') return stop(box.dataset.expired)
      if (s.status === 'cancelled') return stop(box.dataset.cancelled)
      if (s.status === 'failed') return stop(errors[s.error] || box.dataset.failed)
    } catch (e) {
      if (mine !== ctl) return    // aborted by a newer poll
    }
    timer = setTimeout(tick, document.hidden ? 5000 : 2000)
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) tick() })
  window.addEventListener('pageshow', (e) => { if (e.persisted) tick() })
  window.addEventListener('focus', tick)
  window.addEventListener('pagehide', () => { clearTimeout(timer); if (ctl) ctl.abort() })
  tick()
})()
