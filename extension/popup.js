import { toNetscape } from './netscape.js'

const api = globalThis.browser ?? globalThis.chrome
const $ = (id) => document.getElementById(id)
const say = (text, cls) => { $('msg').textContent = text; $('msg').className = cls || '' }

const saved = await api.storage.local.get(['token', 'port'])
if (saved.token) $('token').value = saved.token
if (saved.port) $('port').value = saved.port

$('send').addEventListener('click', async () => {
  const token = $('token').value.trim()
  const port = Number($('port').value)
  if (!token || !(port > 0 && port < 65536)) return say('Enter the token and a valid port', 'err')
  $('send').disabled = true
  try {
    await api.storage.local.set({ token, port })
    const all = [...(await api.cookies.getAll({ domain: 'youtube.com' })), ...(await api.cookies.getAll({ domain: 'google.com' }))]
    const res = await fetch(`http://127.0.0.1:${port}/api/cookies`, {
      method: 'POST', headers: { 'Content-Type': 'text/plain', 'X-Pardeh-Token': token }, body: toNetscape(all),
    })
    if (res.ok) say(`Sent ${(await res.json()).count} cookies.`, 'ok')
    else say(res.status === 403 ? 'Wrong token' : res.status === 429 ? 'Too many attempts, wait a minute' : `Error ${res.status}`, 'err')
  } catch { say('Cannot reach Pardeh on 127.0.0.1', 'err') } finally { $('send').disabled = false }
})
