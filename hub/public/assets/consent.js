// Google Analytics behind an explicit choice (Consent Mode v2, basic implementation): nothing is loaded from Google and no
// cookie is set until the visitor presses "Accept". The choice lives in localStorage on this site only; the footer's
// "Cookie settings" button reopens the banner, and withdrawing consent stops collection and removes the _ga cookies.
const KEY = 'oly-consent'
const GA_ID = document.documentElement.dataset.ga
const banner = document.getElementById('consent')

function readChoice() {
  try { return localStorage.getItem(KEY) } catch { return null }
}
function saveChoice(value) {
  try { localStorage.setItem(KEY, value) } catch { /* private mode: the choice lasts for this page view only */ }
}

window.dataLayer = window.dataLayer || []
// gtag must push the `arguments` object itself, as Google's snippet does; an array is ignored by gtag.js.
function gtag() { window.dataLayer.push(arguments) }
gtag('consent', 'default', { ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied', analytics_storage: 'denied' })

let loaded = false
function startAnalytics() {
  gtag('consent', 'update', { analytics_storage: 'granted' })
  if (loaded || !GA_ID) return
  loaded = true // single load even if "Accept" is pressed twice or the banner is reopened and accepted again
  gtag('js', new Date())
  gtag('config', GA_ID)
  const s = document.createElement('script')
  s.async = true
  s.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(GA_ID)}`
  document.head.appendChild(s)
}

function stopAnalytics() {
  gtag('consent', 'update', { analytics_storage: 'denied' })
  // Remove the analytics cookies Google may already have set (host and parent domain variants).
  const host = location.hostname
  for (const c of document.cookie.split(';')) {
    const name = c.split('=')[0].trim()
    if (name === '_ga' || name.startsWith('_ga_')) {
      for (const domain of ['', `; domain=${host}`, `; domain=.${host.replace(/^www\./, '')}`]) {
        document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/${domain}`
      }
    }
  }
}

function show() {
  if (!banner) return
  banner.hidden = false
  banner.querySelector('[data-consent="accept"]')?.focus({ preventScroll: true })
}
function hide() { if (banner) banner.hidden = true }

function choose(value) {
  saveChoice(value)
  hide()
  value === 'granted' ? startAnalytics() : stopAnalytics()
}

banner?.addEventListener('click', (ev) => {
  const btn = ev.target.closest('[data-consent]')
  if (btn) choose(btn.dataset.consent === 'accept' ? 'granted' : 'denied')
})
document.querySelector('[data-consent-open]')?.addEventListener('click', show)

const choice = readChoice()
if (choice === 'granted') startAnalytics()
else if (choice !== 'denied') show()
