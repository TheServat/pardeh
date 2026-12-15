/** The few bridges from the page to the Tauri shell. In a browser or the PWA none of them exist and callers degrade quietly. */
interface TauriGlobal { core?: { invoke: <T>(command: string, args?: Record<string, unknown>) => Promise<T> } }
declare global { interface Window { __TAURI__?: TauriGlobal } }

export const inDesktopShell = (): boolean => typeof window !== 'undefined' && typeof window.__TAURI__?.core?.invoke === 'function'

/** Call a shell command; rejects when there is no shell. Commands are allowlisted per name in the shell's capabilities. */
export function shellInvoke<T>(command: string, args?: Record<string, unknown>): Promise<T> {
  const invoke = typeof window !== 'undefined' ? window.__TAURI__?.core?.invoke : undefined
  return invoke ? invoke<T>(command, args) : Promise.reject(new Error('no desktop shell'))
}
