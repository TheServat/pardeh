// Pisheyar landing: progressive enhancement only. Without this script (or with reduced motion) the page is complete and shows the
// final state of every animation. Everything here is paused while off screen or while the tab is hidden.
const root = document.documentElement
root.classList.add('js')
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const finePointer = matchMedia('(hover: hover) and (pointer: fine)').matches
if (!reduced) root.classList.add('motion')

// Animated blocks run only while they are on screen (CSS pauses `[data-live]:not(.inview)`), and everything pauses in a hidden tab.
const live = [...document.querySelectorAll('[data-live]')]
if ('IntersectionObserver' in window) {
  const seen = new IntersectionObserver((entries) => {
    for (const en of entries) en.target.classList.toggle('inview', en.isIntersecting)
  }, { rootMargin: '60px 0px' })
  for (const el of live) seen.observe(el)
} else for (const el of live) el.classList.add('inview')
document.addEventListener('visibilitychange', () => root.classList.toggle('paused', document.hidden))

// Header turns solid once the page scrolls; subtle parallax for the few decorative layers (transform only, visible ones only).
const header = document.getElementById('top')
const layers = [...document.querySelectorAll('.px[data-depth]')]
const onScreen = new Set()
if (layers.length && 'IntersectionObserver' in window && !reduced) {
  const io = new IntersectionObserver((entries) => {
    for (const en of entries) en.isIntersecting ? onScreen.add(en.target) : onScreen.delete(en.target)
    paint()
  }, { rootMargin: '120px 0px' })
  for (const el of layers) io.observe(el)
}
function paint() {
  const vh = innerHeight
  for (const el of onScreen) {
    const r = (el.parentElement || el).getBoundingClientRect()
    const off = Math.max(-1, Math.min(1, (r.top + r.height / 2 - vh / 2) / vh))
    el.style.setProperty("--py", `${Math.max(-48, Math.min(48, off * 900 * Number(el.dataset.depth))).toFixed(1)}px`)
  }
}
let ticking = false
addEventListener('scroll', () => {
  if (ticking) return
  ticking = true
  requestAnimationFrame(() => { header.classList.toggle('solid', scrollY > 10); paint(); ticking = false })
}, { passive: true })
header.classList.toggle('solid', scrollY > 10)

// Hero player demo: subtitles appear word by word, a word is tapped, its card pops, the word is saved, next scene.
// One async script with a gate: it waits (without drifting) whenever the demo is off screen or the tab is hidden.
const demo = document.querySelector('[data-demo]')
if (demo && !reduced) {
  const scenes = [...demo.querySelectorAll('.scene')]
  const bar = demo.querySelector('[data-progress]')
  let visible = true, wake = null
  const active = () => visible && !document.hidden
  const gate = () => (active() ? Promise.resolve() : new Promise((r) => { wake = r }))
  const resume = () => { if (active() && wake) { const w = wake; wake = null; w() } }
  new IntersectionObserver((en) => { visible = en[0].isIntersecting; resume() }, { threshold: 0.2 }).observe(demo)
  document.addEventListener('visibilitychange', resume)
  const wait = async (ms) => {
    for (let left = ms; left > 0; left -= 100) { await gate(); await new Promise((r) => setTimeout(r, Math.min(left, 100))) }
  }
  const reset = (sc) => {
    sc.classList.remove('on', 'hit', 'showcard', 'cur', 'click', 'saved')
    for (const w of sc.querySelectorAll('.w')) w.classList.remove('on')
  }
  demo.classList.add('live')
  for (const sc of scenes) reset(sc)

  const play = async (sc, k) => {
    const en = [...sc.querySelectorAll('.en .w')], fa = [...sc.querySelectorAll('.fa .w')]
    const subs = sc.querySelector('.subs'), cursor = sc.querySelector('.cursor'), dict = sc.querySelector('.dict')
    const target = sc.querySelector('.en .w[data-hit]')
    const total = 8600
    if (bar) {
      bar.style.transition = 'none'; bar.style.transform = `scaleX(${k / scenes.length})`
      void bar.offsetWidth
      bar.style.transition = `transform ${total}ms linear`; bar.style.transform = `scaleX(${(k + 1) / scenes.length})`
    }
    sc.classList.add('on')
    await wait(700)
    let shown = 0
    for (let i = 0; i < en.length; i++) {
      en[i].classList.add('on')
      // The Persian line keeps pace with the English one (it has a different number of words).
      const until = Math.round(((i + 1) / en.length) * fa.length)
      for (; shown < until; shown++) fa[shown].classList.add('on')
      await wait(230)
    }
    await wait(700)
    if (target) {
      const line = target.offsetParent
      const x = line.offsetLeft + target.offsetLeft + target.offsetWidth * 0.5
      const y = line.offsetTop + target.offsetTop + target.offsetHeight * 0.55
      cursor.style.transition = 'none'
      cursor.style.setProperty('--x', `${x + 70}px`); cursor.style.setProperty('--y', `${y + 80}px`)
      void cursor.offsetWidth
      cursor.style.transition = ''
      sc.classList.add('cur')
      cursor.style.setProperty('--x', `${x}px`); cursor.style.setProperty('--y', `${y}px`)
      await wait(950)
      sc.classList.add('click', 'hit')
      await wait(160)
      const half = dict.offsetWidth / 2
      dict.style.left = `${Math.max(half + 6, Math.min(subs.clientWidth - half - 6, x))}px`
      sc.classList.add('showcard')
      await wait(2300)
      sc.classList.add('saved')
      await wait(1500)
    } else await wait(2500)
    sc.classList.remove('on', 'cur', 'click')
    await wait(700)
    reset(sc)
  }
  ;(async () => {
    for (let k = 0; ; k = (k + 1) % scenes.length) await play(scenes[k], k)
  })()
}

// Mobile menu: accessible disclosure (button state, Escape returns focus, closes on link, outside click or desktop width).
const menuBtn = document.querySelector('.menu-btn')
const nav = document.getElementById('nav')
function setMenu(open, focus) {
  menuBtn.setAttribute('aria-expanded', String(open))
  nav.classList.toggle('open', open)
  header.classList.toggle('menu-open', open)
  if (!open && focus) menuBtn.focus()
}
if (menuBtn && nav) {
  menuBtn.addEventListener('click', () => setMenu(menuBtn.getAttribute('aria-expanded') !== 'true', false))
  nav.addEventListener('click', (ev) => { if (ev.target.closest('a')) setMenu(false, false) })
  addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && nav.classList.contains('open')) setMenu(false, true) })
  document.addEventListener('click', (ev) => { if (nav.classList.contains('open') && !ev.target.closest('#top')) setMenu(false, false) })
  matchMedia('(min-width: 1101px)').addEventListener('change', (m) => { if (m.matches) setMenu(false, false) })
}

// Hero player follows the pointer a little (fine pointers only).
const wrap = document.querySelector('[data-tilt]')
const stage = wrap?.querySelector('.stage')
if (wrap && stage && finePointer && !reduced) {
  wrap.addEventListener('pointermove', (ev) => {
    const r = wrap.getBoundingClientRect()
    const x = (ev.clientX - r.left) / r.width - 0.5
    const y = (ev.clientY - r.top) / r.height - 0.5
    stage.style.setProperty('--ry', `${(x * 8).toFixed(2)}deg`)
    stage.style.setProperty('--rx', `${(-y * 6).toFixed(2)}deg`)
  })
  wrap.addEventListener('pointerleave', () => { stage.style.removeProperty('--ry'); stage.style.removeProperty('--rx') })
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

// Models: "where does translation run" switch (shows what changes: badge, connector, note).
const route = document.querySelector('.route')
if (route) {
  for (const b of route.querySelectorAll('[data-mode]')) {
    b.addEventListener('click', () => {
      route.dataset.route = b.dataset.mode
      for (const o of route.querySelectorAll('[data-mode]')) o.setAttribute('aria-pressed', String(o === b))
    })
  }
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
