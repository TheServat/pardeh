// Oly landing: progressive enhancement only. Without this script the page is complete and readable.
const root = document.documentElement
root.classList.add('js')
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const finePointer = matchMedia('(hover: hover) and (pointer: fine)').matches

// Staggered reveal on scroll (delays come from data-d, set through the CSSOM so the CSP needs no inline styles).
const io = 'IntersectionObserver' in window
  ? new IntersectionObserver((entries) => {
    for (const en of entries) if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target) }
  }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 })
  : null
for (const el of document.querySelectorAll('.reveal')) {
  if (el.dataset.d) el.style.setProperty('--d', `${Number(el.dataset.d) || 0}ms`)
  if (io && !reduced) io.observe(el); else el.classList.add('in')
}

// Header: solid once the page scrolls, hidden while scrolling down, back on the way up.
const top = document.getElementById('top')
let lastY = scrollY
let ticking = false
addEventListener('scroll', () => {
  if (ticking) return
  ticking = true
  requestAnimationFrame(() => {
    const y = scrollY
    top.classList.toggle('solid', y > 10)
    top.classList.toggle('hide', y > 400 && y > lastY + 4)
    if (y < lastY - 4 || y < 400) top.classList.remove('hide')
    lastY = y
    ticking = false
  })
}, { passive: true })

// 3D tilt of the hero device and magnetic buttons, for a mouse only.
if (finePointer && !reduced) {
  const stage = document.querySelector('[data-tilt]')
  const device = stage?.querySelector('.device')
  const rtl = root.dir === 'rtl'
  if (stage && device) {
    stage.addEventListener('pointermove', (ev) => {
      const r = stage.getBoundingClientRect()
      const x = (ev.clientX - r.left) / r.width - 0.5
      const y = (ev.clientY - r.top) / r.height - 0.5
      device.style.setProperty('--ry', `${(rtl ? 10 : -10) + x * 14}deg`)
      device.style.setProperty('--rx', `${6 - y * 10}deg`)
    })
    stage.addEventListener('pointerleave', () => { device.style.removeProperty('--ry'); device.style.removeProperty('--rx') })
  }
  for (const b of document.querySelectorAll('.magnetic')) {
    b.addEventListener('pointermove', (ev) => {
      const r = b.getBoundingClientRect()
      b.style.transform = `translate(${(ev.clientX - r.left - r.width / 2) * 0.18}px, ${(ev.clientY - r.top - r.height / 2) * 0.28}px)`
    })
    b.addEventListener('pointerleave', () => { b.style.transform = '' })
  }
  for (const c of document.querySelectorAll('.card')) {
    c.addEventListener('pointermove', (ev) => {
      const r = c.getBoundingClientRect()
      c.style.setProperty('--mx', `${ev.clientX - r.left}px`)
      c.style.setProperty('--my', `${ev.clientY - r.top}px`)
    })
  }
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
