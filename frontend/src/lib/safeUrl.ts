import { api } from '../api'
import { toastError } from '../toasts'
import { inDesktopShell } from './desktop'

/** Only http(s) links may become an href or be opened: a `javascript:` or `data:` source URL must never run. */
export function safeHttpUrl(url: string | null | undefined): string | null {
  if (!url) return null
  try {
    const u = new URL(url)
    return u.protocol === 'https:' || u.protocol === 'http:' ? u.href : null
  } catch { return null }
}

/**
 * Open an external page. The desktop webview cannot open windows or follow target=_blank, so there the engine opens the
 * URL in the system browser (it validates scheme and host again: this client check is no protection). Elsewhere the
 * browser does it. Fire-and-forget; a refusal is shown as a toast.
 */
export function openExternalUrl(url: string): void {
  if (!inDesktopShell()) { window.open(url, '_blank', 'noopener,noreferrer'); return }
  api.openUrl(url).catch(toastError)
}

/** Click handler for `<a href target=_blank>`: in the desktop shell take over the click, in a browser let the link work. */
export function onExternalClick(e: MouseEvent, url: string | null | undefined): void {
  const safe = safeHttpUrl(url)
  if (!safe || !inDesktopShell()) return
  e.preventDefault()
  openExternalUrl(safe)
}
