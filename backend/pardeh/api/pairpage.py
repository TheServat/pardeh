"""The local pairing page the extension recognises (`/oly-pair`).

Pisheyar opens it in the user's browser as `http://127.0.0.1:<port>/oly-pair#<one-time code>`. The code sits in the URL
fragment, which browsers never send to a server, so it cannot reach an access log; the script removes it from the address
bar right away. The extension's content script (matching only this path on 127.0.0.1) hands the code to the extension,
which exchanges it for the pairing token. The page holds no secret and no data: without the extension it only explains
what to do. The script is a separate file because the page's CSP forbids inline scripts.
"""
from __future__ import annotations

PAIR_PATH = "/oly-pair"
SCRIPT_PATH = "/oly-pair.js"

HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>Pisheyar</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{font:16px system-ui,sans-serif;background:#0b0a0f;color:#eee;display:grid;place-items:center;min-height:100vh;margin:0}
main{max-width:30rem;padding:2rem;text-align:center}h1{font-size:1.5rem;margin:0 0 1rem}
#msg{line-height:1.8}.ok{color:#5fd28a}.err{color:#ff8a8a}
</style></head><body><main><h1>Pisheyar</h1><p id="msg"></p></main><script src="/oly-pair.js"></script></body></html>
"""

SCRIPT = """(() => {
  const fa = (navigator.language || '').startsWith('fa')
  const T = fa ? {
    wait: 'در حال اتصال افزونه…', ok: 'افزونه به پیشه‌یار وصل شد و کوکی‌ها ارسال شد. می‌توانید این صفحه را ببندید.',
    paired: 'افزونه به پیشه‌یار وصل شد. اگر کوکی ارسال نشد، روی آیکن افزونه کلیک کنید.',
    none: 'افزونهٔ پیشه‌یار پیدا نشد. ابتدا افزونه را نصب کنید، بعد در پیشه‌یار دوباره «اتصال خودکار» را بزنید.',
    old: 'این پیوند منقضی شده است. در پیشه‌یار دوباره «اتصال خودکار» را بزنید.', bad: 'اتصال انجام نشد.',
  } : {
    wait: 'Connecting the extension…', ok: 'The extension is connected to Pisheyar and your cookies were sent. You can close this page.',
    paired: 'The extension is connected to Pisheyar. If no cookies were sent, click the extension icon.',
    none: 'The Pisheyar extension was not found. Install it first, then press "Connect automatically" in Pisheyar again.',
    old: 'This link has expired. Press "Connect automatically" in Pisheyar again.', bad: 'Connecting failed.',
  }
  const msg = document.getElementById('msg')
  const say = (text, cls) => { msg.textContent = text; msg.className = cls || '' }
  const code = decodeURIComponent(location.hash.slice(1))
  history.replaceState(null, '', location.pathname)  // the code leaves the address bar and the history entry
  if (!code) return say(T.old, 'err')
  say(T.wait)
  let done = false
  window.addEventListener('message', (e) => {
    if (e.source !== window || e.origin !== location.origin || !e.data || e.data.oly !== 'paired') return
    done = true
    if (e.data.ok) say(e.data.sent ? T.ok : T.paired, 'ok')
    else say(e.data.error === 'refused' ? T.old : T.bad, 'err')
  })
  // The extension may start listening a moment after the page: offer the code a few times (it is redeemed only once).
  let n = 0
  const timer = setInterval(() => {
    if (done || ++n > 8) { clearInterval(timer); if (!done) say(T.none, 'err'); return }
    window.postMessage({ oly: 'pair', code }, location.origin)
  }, 400)
})()
"""
