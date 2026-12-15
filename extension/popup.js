import { findEngine, sendCookies } from './oly.js'

const api = globalThis.browser ?? globalThis.chrome
const $ = (id) => document.getElementById(id)
const tr = (key, sub) => api.i18n.getMessage(key, sub)
const say = (text, cls) => { $('msg').textContent = text; $('msg').className = cls || '' }
for (const el of document.querySelectorAll('[data-i18n]')) el.textContent = tr(el.dataset.i18n)

const saved = await api.storage.local.get(['token', 'port', 'preferred'])
if (saved.token) $('token').value = saved.token
if (saved.port) $('port').value = saved.port
$('state').textContent = saved.token ? tr('paired') : tr('notPaired')

$('send').addEventListener('click', async () => {
  const token = $('token').value.trim()
  const port = Number($('port').value)
  if (!token || !(port > 0 && port < 65536)) return say(tr('enterToken'), 'err')
  $('send').disabled = true
  try {
    const engine = await findEngine(api, fetch, { port, preferred: saved.preferred })  // survives an Pisheyar restart on another port
    if (!engine) return say(tr('notFound'), 'err')
    await api.storage.local.set({ token })
    $('port').value = engine.port
    say(tr('sent', String(await sendCookies(api, fetch, engine.port, token))), 'ok')
  } catch (e) {
    say(e.message === 'forbidden' ? tr('wrongToken') : e.message === 'throttled' ? tr('tooMany') : e.message.startsWith('http') ? tr('error', e.message.slice(4)) : tr('notFound'), 'err')
  } finally { $('send').disabled = false }
})
