/** Helpers of the library folder list: the native folder dialog, path display and error texts. */
import { t } from '../i18n'
import { inDesktopShell, shellInvoke } from './desktop'

/**
 * Ask the user for folders with the native dialog (Tauri dialog plugin, `plugin:dialog|open`, several folders allowed).
 * Returns null when there is no desktop shell (plain browser: the caller shows a text input instead) or when the dialog
 * could not be opened; an empty array means the user cancelled.
 */
export async function pickFolders(title: string): Promise<string[] | null> {
  if (!inDesktopShell()) return null
  try {
    const r = await shellInvoke<string | string[] | null>('plugin:dialog|open', { options: { directory: true, multiple: true, title } })
    return r == null ? [] : Array.isArray(r) ? r : [r]
  } catch { return null }
}

/** Split a path for middle truncation: the head shrinks with an ellipsis, the last segment always stays readable. */
export function splitPath(path: string): { head: string; tail: string } {
  const trimmed = path.replace(/[\\/]+$/, '')
  const i = Math.max(trimmed.lastIndexOf('\\'), trimmed.lastIndexOf('/'))
  return i <= 0 ? { head: '', tail: trimmed || path } : { head: trimmed.slice(0, i), tail: trimmed.slice(i) }
}

/** Map an API error message of the form `code:path` (or `code`) to a localized sentence, with the path when there is one. */
export function folderErrorText(message: string): string {
  const i = message.indexOf(':')
  const code = i < 0 ? message : message.slice(0, i)
  const path = i < 0 ? '' : message.slice(i + 1)
  const text = t('fl_e_' + code)
  return text === 'fl_e_' + code ? message : path ? `${text} (${path})` : text
}
