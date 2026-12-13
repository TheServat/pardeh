/* Pardeh service worker: caches ONLY the app shell so the UI opens instantly and installs as a PWA.
 * It never touches /api/* (library data, SSE, media streams, subtitles), range requests or non-GET requests,
 * so video and live data always come straight from the server. Service workers need localhost or HTTPS. */
const CACHE = 'pardeh-shell-v2'  // bump whenever a SHELL file changes (brand icons in v2)
const SHELL = ['/', '/manifest.json', '/icon-192.png', '/icon-512.png', '/favicon.svg']

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()))
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const req = event.request
  const url = new URL(req.url)
  if (req.method !== 'GET' || url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api/') || req.headers.has('range')) return  // data and media: network only, untouched
  if (req.mode === 'navigate') {  // network first so a new build is picked up; cached shell when offline
    event.respondWith(fetch(req).then((res) => { if (res.ok) caches.open(CACHE).then((c) => c.put('/', res.clone())); return res }).catch(() => caches.match('/')))
    return
  }
  if (url.pathname.startsWith('/assets/') || SHELL.includes(url.pathname)) {  // hashed build files never change: cache first
    event.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok) caches.open(CACHE).then((c) => c.put(req, res.clone()))
      return res
    })))
  }
})
