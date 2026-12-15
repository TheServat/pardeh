/**
 * Registers the app-shell service worker (production builds only).
 * Service workers need a secure context (localhost or HTTPS); on a plain-HTTP LAN address the browser skips this
 * silently and Pisheyar simply works as a normal web page.
 */
export function registerServiceWorker(): void {
  if (!import.meta.env.PROD || typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => undefined)  // best effort, the app works without it
  })
}
