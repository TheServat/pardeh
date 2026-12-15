// Pisheyar background: subtitle words drift slowly in reading direction; now and then one lights amber and becomes its
// Persian or English pair. One fixed canvas behind the page (paper and night sections get their own ink), 30 fps cap,
// dpr cap, fewer words on small or weak devices, paused off screen / in a hidden tab, one static frame for reduced motion.
const root = document.documentElement
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const pairs = JSON.parse(document.getElementById('bgwords')?.textContent || '[]')
const cvs = document.createElement('canvas')
const g = cvs.getContext('2d')
if (g && pairs.length) {
  cvs.className = 'bgfx'; cvs.setAttribute('aria-hidden', 'true')
  const flow = root.dir === 'rtl' ? -1 : 1
  const weak = (navigator.hardwareConcurrency || 8) <= 4 || (navigator.deviceMemory || 8) <= 4
  const rnd = (a, b) => a + Math.random() * (b - a)
  const pick = () => pairs[(Math.random() * pairs.length) | 0]
  let W = 0, H = 0, dpr = 1, night = [], ps = [], last = 0, raf = 0, on = true, ready = false

  const fontOf = (p) => `700 ${p.s}px V, Vazirmatn, system-ui, sans-serif`
  const spawn = (p, first) => {
    const [en, fa] = pick(), isFa = Math.random() < 0.4
    p.en = en; p.fa = fa; p.lang = isFa ? 1 : 0; p.d = rnd(0.1, 0.45); p.s = Math.round(rnd(15, 27) * (0.7 + p.d))
    p.v = rnd(5, 13) * (0.5 + p.d * 2); p.a = rnd(0.08, 0.13); p.y = rnd(0, H + 80); p.tr = 0
    g.font = fontOf(p); g.direction = isFa ? 'rtl' : 'ltr'
    p.w = g.measureText(isFa ? fa : en).width
    p.x = first ? rnd(-p.w, W) : flow > 0 ? -p.w - 10 : W + 10
  }
  const size = () => {
    dpr = Math.min(devicePixelRatio || 1, weak ? 1 : 1.5)
    W = innerWidth; H = innerHeight
    cvs.width = Math.round(W * dpr); cvs.height = Math.round(H * dpr)
    g.setTransform(dpr, 0, 0, dpr, 0, 0)
    const n = Math.max(7, Math.round((W * H) / 52000 * (weak ? 0.6 : 1)))
    while (ps.length > n) ps.pop()
    while (ps.length < n) { const p = {}; spawn(p, true); ps.push(p) }
    night = [...document.querySelectorAll('.night')].map((e) => { const r = e.getBoundingClientRect(); return [r.top + scrollY, r.height] })
  }
  const clamp01 = (v) => Math.max(0, Math.min(1, v))

  const words = (now, night1, rects) => {
    g.textBaseline = 'alphabetic'; g.textAlign = 'left'
    const base = night1 ? '179,173,255' : '79,70,216', amber = night1 ? '245,154,78' : '214,112,24'
    const sy = scrollY, span = H + 80
    for (const p of ps) {
      const y = ((((p.y - sy * p.d) % span) + span) % span) - 40
      g.font = fontOf(p)
      let e = p.tr ? (now - p.tr) / 1000 : -1, k = 0, fOld = 1, fNew = 0
      if (e >= 0) { k = e < 0.4 ? e / 0.4 : e < 2.4 ? 1 : clamp01(1 - (e - 2.4)); fNew = clamp01((e - 0.6) / 0.5); fOld = 1 - fNew }
      const cur = p.lang ? p.fa : p.en, other = p.lang ? p.en : p.fa
      for (const [txt, f, rtl] of e >= 0 ? [[cur, fOld, p.lang], [other, fNew, !p.lang]] : [[cur, 1, p.lang]]) {
        if (f <= 0) continue
        g.direction = rtl ? 'rtl' : 'ltr'
        g.fillStyle = `rgba(${base},${(p.a * f * (1 - k)) * (night1 ? 1.15 : 1)})`; g.fillText(txt, p.x, y)
        if (k > 0) { g.fillStyle = `rgba(${amber},${0.32 * f * k})`; g.fillText(txt, p.x, y) }
      }
    }
  }

  const frame = (now) => {
    const dt = Math.min(0.05, (now - last) / 1000); last = now
    const sy = scrollY
    for (const p of ps) {
      p.x += flow * p.v * dt
      if (p.tr && now - p.tr > 3400) { p.lang ^= 1; p.tr = 0 }
      if (flow > 0 ? p.x > W + 10 : p.x < -p.w - 10) spawn(p, false)
    }
    {
      // Start a translation about every 3.5 s on a visible word that is not already busy.
      if (now - (frame.t || 0) > 3500 && !ps.some((p) => p.tr)) {
        frame.t = now
        // Never light a word that sits under reading text.
        const text = [...document.querySelectorAll('.hero-copy, .sec-head, .copy, .step-txt, .card-text')].map((e) => e.getBoundingClientRect())
        const c = ps.filter((p) => {
          const y = (((p.y - sy * p.d) % (H + 80)) + H + 80) % (H + 80) - 40
          return p.x > 20 && p.x + p.w < W - 20 && !text.some((r) => p.x + p.w > r.left - 10 && p.x < r.right + 10 && y > r.top - 24 && y < r.bottom + 24)
        })
        if (c.length) c[(Math.random() * c.length) | 0].tr = now
      }
    }
    g.clearRect(0, 0, W, H)
    const rects = night.map(([t, h]) => [t - sy, h]).filter(([t, h]) => t < H && t + h > 0)
    g.fillStyle = '#0e0c24'
    for (const [t, h] of rects) g.fillRect(0, t, W, h)
    g.save(); g.beginPath(); g.rect(0, 0, W, H); for (const [t, h] of rects) g.rect(0, t, W, h); g.clip('evenodd')
    words(now, false); g.restore()
    if (rects.length) { g.save(); g.beginPath(); for (const [t, h] of rects) g.rect(0, t, W, h); g.clip(); words(now, true); g.restore() }
  }

  const loop = (now) => {
    raf = 0
    if (!on || document.hidden) return
    if (now - last >= 32) frame(now)
    raf = requestAnimationFrame(loop)
  }
  const run = () => { if (!raf && on && !document.hidden && !reduced) { last = performance.now(); raf = requestAnimationFrame(loop) } }
  const still = () => { // reduced motion: one static frame, repainted when the view changes
    for (const p of ps) p.tr = 0
    const c = ps.find((p) => p.x > 40 && p.x + p.w < W - 40)
    if (c) c.tr = performance.now() - 1400
    last = performance.now() - 16; frame(performance.now())
  }
  const start = () => {
    ready = true; size(); document.body.prepend(cvs); root.classList.add('bgfx-on')
    if (reduced) { still(); let q = 0; addEventListener('scroll', () => { if (!q) q = requestAnimationFrame(() => { q = 0; still() }) }, { passive: true }) }
    else {
      frame(performance.now())
      new IntersectionObserver((en) => { on = en[0].isIntersecting; run() }).observe(document.querySelector('main'))
      document.addEventListener('visibilitychange', run); run()
    }
  }
  let rt = 0
  addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(() => { if (!ready) return; size(); reduced ? still() : frame(performance.now()) }, 150) })
  ;(document.fonts?.ready || Promise.resolve()).then(start)
}
