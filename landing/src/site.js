// Oly landing: progressive enhancement only. Without this script the page is complete and readable.
const root = document.documentElement
root.classList.add('js')
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const finePointer = matchMedia('(hover: hover) and (pointer: fine)').matches

// Scroll reveal for blocks below the fold only. The hero is never hidden, so the product shot is visible whatever happens here.
const io = 'IntersectionObserver' in window
  ? new IntersectionObserver((entries) => {
    for (const en of entries) if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target) }
  }, { rootMargin: '0px 0px -6% 0px', threshold: 0.05 })
  : null
for (const el of document.querySelectorAll('.reveal')) if (io && !reduced) io.observe(el); else el.classList.add('in')
// Failsafe: whatever the observer did, nothing stays hidden after a few seconds.
setTimeout(() => { for (const el of document.querySelectorAll('.reveal:not(.in)')) el.classList.add('in') }, 4000)

// Header turns solid once the page scrolls.
const top = document.getElementById('top')
let ticking = false
addEventListener('scroll', () => {
  if (ticking) return
  ticking = true
  requestAnimationFrame(() => { top.classList.toggle('solid', scrollY > 10); ticking = false })
}, { passive: true })

// Hero background: drifting soft light and waveform lines on a canvas. Capped at 1.5x pixel ratio and 30 fps, paused while the hero is off
// screen or the tab is hidden, drawn once (static) with reduced motion. The CSS gradient underneath is the no-JS fallback.
const cvs = document.querySelector('canvas.bg')
const g = cvs?.getContext('2d')
if (cvs && g) {
  const hero = cvs.parentElement
  let w = 0, h = 0, dpr = 1, raf = 0, last = 0, visible = true
  const blobs = [[0.12, 0.15, 0.5, '122,109,240', 0.2, 0.00011, 0], [0.9, 0.85, 0.42, '245,154,78', 0.2, 0.00009, 2], [0.55, 0.05, 0.36, '170,160,245', 0.26, 0.00013, 4]]
  const size = () => {
    dpr = Math.min(devicePixelRatio || 1, 1.5)
    w = hero.clientWidth; h = hero.clientHeight
    cvs.width = Math.round(w * dpr); cvs.height = Math.round(h * dpr)
    g.setTransform(dpr, 0, 0, dpr, 0, 0)
  }
  const draw = (t) => {
    g.clearRect(0, 0, w, h)
    for (const [bx, by, br, rgb, a, sp, ph] of blobs) {
      const x = (bx + Math.sin(t * sp + ph) * 0.08) * w, y = (by + Math.cos(t * sp * 1.3 + ph) * 0.1) * h, r = br * Math.max(w, h) * 0.6
      const grad = g.createRadialGradient(x, y, 0, x, y, r)
      grad.addColorStop(0, `rgba(${rgb},${a})`); grad.addColorStop(1, `rgba(${rgb},0)`)
      g.fillStyle = grad; g.fillRect(0, 0, w, h)
    }
    g.lineWidth = 1.5
    for (let k = 0; k < 5; k++) {
      g.beginPath()
      g.strokeStyle = `rgba(79,70,216,${0.1 - k * 0.012})`
      const base = h * (0.62 + k * 0.07), amp = 14 + k * 5
      for (let x = 0; x <= w; x += 12) {
        const y = base + Math.sin(x * 0.006 + t * 0.0006 * (1 + k * 0.25) + k) * amp + Math.sin(x * 0.017 - t * 0.0009 + k * 2) * amp * 0.35
        x ? g.lineTo(x, y) : g.moveTo(x, y)
      }
      g.stroke()
    }
  }
  const loop = (t) => {
    raf = 0
    if (!visible || document.hidden) return
    if (t - last > 33) { last = t; draw(t) }
    raf = requestAnimationFrame(loop)
  }
  const start = () => { if (!raf && visible && !document.hidden && !reduced) raf = requestAnimationFrame(loop) }
  size(); draw(2000)
  new ResizeObserver(() => { size(); draw(performance.now()) }).observe(hero)
  if (!reduced) {
    new IntersectionObserver((en) => { visible = en[0].isIntersecting; start() }).observe(hero)
    document.addEventListener('visibilitychange', start)
    start()
  }
}

// Mobile menu: accessible disclosure (button state, Escape returns focus, closes on link, outside click or desktop width).
const menuBtn = document.querySelector('.menu-btn')
const nav = document.getElementById('nav')
function setMenu(open, focus) {
  menuBtn.setAttribute('aria-expanded', String(open))
  nav.classList.toggle('open', open)
  top.classList.toggle('menu-open', open)
  if (!open && focus) menuBtn.focus()
}
if (menuBtn && nav) {
  menuBtn.addEventListener('click', () => setMenu(menuBtn.getAttribute('aria-expanded') !== 'true', false))
  nav.addEventListener('click', (ev) => { if (ev.target.closest('a')) setMenu(false, false) })
  addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && nav.classList.contains('open')) setMenu(false, true) })
  document.addEventListener('click', (ev) => { if (nav.classList.contains('open') && !ev.target.closest('#top')) setMenu(false, false) })
  matchMedia('(min-width: 1041px)').addEventListener('change', (m) => { if (m.matches) setMenu(false, false) })
}

// Hero window: drop the 3D tilt (plain flat frame) if the screenshot cannot be decoded, and follow the mouse otherwise.
const stage = document.querySelector('[data-tilt]')
const win = stage?.querySelector('.win')
const shot = win?.querySelector('img')
if (stage && shot) shot.decode().catch(() => stage.classList.add('flat'))
if (stage && win && finePointer && !reduced) {
  const rtl = root.dir === 'rtl'
  stage.addEventListener('pointermove', (ev) => {
    const r = stage.getBoundingClientRect()
    const x = (ev.clientX - r.left) / r.width - 0.5
    const y = (ev.clientY - r.top) / r.height - 0.5
    win.style.setProperty('--ry', `${(rtl ? 9 : -9) + x * 10}deg`)
    win.style.setProperty('--rx', `${5 - y * 8}deg`)
  })
  stage.addEventListener('pointerleave', () => { win.style.removeProperty('--ry'); win.style.removeProperty('--rx') })
}

// Screenshot tabs (WAI-ARIA tabs: click, arrows, Home/End).
const tabs = [...document.querySelectorAll('[role="tab"]')]
function select(tab, focus) {
  for (const t of tabs) {
    const on = t === tab
    t.setAttribute('aria-selected', String(on))
    t.tabIndex = on ? 0 : -1
    document.getElementById(t.getAttribute('aria-controls')).hidden = !on
  }
  if (focus) tab.focus()
}
for (const t of tabs) {
  t.addEventListener('click', () => select(t, false))
  t.addEventListener('keydown', (ev) => {
    const i = tabs.indexOf(t)
    const fwd = root.dir === 'rtl' ? 'ArrowLeft' : 'ArrowRight'
    const back = root.dir === 'rtl' ? 'ArrowRight' : 'ArrowLeft'
    const next = ev.key === fwd ? tabs[(i + 1) % tabs.length] : ev.key === back ? tabs[(i - 1 + tabs.length) % tabs.length]
      : ev.key === 'Home' ? tabs[0] : ev.key === 'End' ? tabs[tabs.length - 1] : null
    if (next) { ev.preventDefault(); select(next, true) }
  })
}

// Downloads: highlight this visitor's system and, when a release exists, link the right file directly.
const i18n = JSON.parse(document.getElementById('i18n').textContent)
const ua = navigator.userAgent
const os = /Windows/i.test(ua) ? 'windows' : /Mac/i.test(ua) ? 'mac-arm' : /Linux|X11/i.test(ua) && !/Android/i.test(ua) ? 'linux' : null
const mine = os && document.querySelector(`.os[data-os="${os}"]`)
if (mine) {
  mine.classList.add('mine')
  const hint = document.querySelector('[data-os-hint]')
  if (hint) hint.textContent = `${i18n.for} ${i18n.labels[os]}`
}
const PATTERNS = {
  windows: /windows-x64-setup\.exe$/i, 'mac-arm': /macos-arm64\.dmg$/i, 'mac-intel': /macos-x64\.dmg$/i, linux: /linux-x64\.AppImage$/i,
}
const ctrl = new AbortController()
setTimeout(() => ctrl.abort(), 6000)  // GitHub may be slow or blocked: the static links to the releases page stay
fetch('https://api.github.com/repos/TheServat/pardeh/releases/latest', { signal: ctrl.signal, headers: { Accept: 'application/vnd.github+json' } })
  .then((r) => (r.ok ? r.json() : null))
  .then((rel) => {
    if (!rel || !Array.isArray(rel.assets)) return
    const version = String(rel.tag_name || '').replace(/^v/, '')
    for (const card of document.querySelectorAll('.os')) {
      const asset = rel.assets.find((a) => PATTERNS[card.dataset.os]?.test(a.name))
      if (!asset || !/^https:\/\/github\.com\//.test(asset.browser_download_url)) continue
      card.href = asset.browser_download_url
      card.querySelector('[data-file]').textContent = `${asset.name} · ${(asset.size / 1048576).toFixed(0)} MB`
    }
    const note = document.querySelector('[data-dl-note]')
    if (note && version) note.textContent = `${i18n.version} ${version}`
    const primary = document.querySelector('[data-primary-dl]')
    if (primary && mine && mine.href.includes('/download/')) primary.href = mine.href
  })
  .catch(() => {})
