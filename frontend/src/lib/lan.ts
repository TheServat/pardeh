import { api } from '../api'

const PREFIX = '#lan='

/**
 * A phone scans the QR code with link `http://<pc>:<port>/#lan=<token>`. The token lives in the URL fragment so it is
 * never sent to the server in a request line (and therefore never reaches access logs). We exchange it for a cookie
 * once and strip it from the address bar and history. The token is never logged.
 */
export async function consumeLanToken(loc: Location = location, hist: History = history): Promise<boolean> {
  if (!loc.hash.startsWith(PREFIX)) return false
  const token = decodeURIComponent(loc.hash.slice(PREFIX.length))
  hist.replaceState(null, '', loc.pathname + loc.search)  // strip first, even if the exchange fails
  if (!token) return false
  try { await api.enterLan(token); return true } catch { return false }
}
