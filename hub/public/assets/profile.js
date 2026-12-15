// Profile step: live username availability (debounced; only the newest answer is shown) and background colour preview.
(() => {
  const box = document.getElementById('profile')
  if (!box) return
  const input = document.getElementById('username')
  const state = document.getElementById('username-state')
  const save = document.getElementById('username-save')
  const msg = JSON.parse(box.dataset.msg || '{}')
  const rules = state.textContent
  let timer = null
  let ctl = null
  let seq = 0
  input.addEventListener('input', () => {
    clearTimeout(timer)
    if (ctl) ctl.abort()
    const name = input.value.trim()
    state.className = 'muted'
    if (name === '') { state.textContent = rules; return }
    state.textContent = msg.checking
    timer = setTimeout(async () => {
      const mine = ++seq
      ctl = new AbortController()
      try {
        const r = await fetch(`${box.dataset.checkUrl}?name=${encodeURIComponent(name)}`, { headers: { Accept: 'application/json' }, credentials: 'same-origin', signal: ctl.signal })
        if (mine !== seq) return
        if (r.status === 429) { state.textContent = rules; return }
        const j = await r.json()
        state.textContent = j.available ? msg.ok : (msg[j.reason] || rules)
        state.className = j.available ? 'ok' : 'bad'
      } catch (e) { /* aborted by a newer keystroke, or offline: the server checks again on submit */ }
    }, 350)
  })
  // Background swatches recolour the icon thumbnails.
  for (const dot of document.querySelectorAll('.dot')) dot.style.background = dot.dataset.bg
  for (const radio of document.querySelectorAll('input[name="bg"]')) {
    radio.addEventListener('change', () => {
      for (const img of document.querySelectorAll('img[data-preset]')) {
        img.src = `/avatars/preset/${img.dataset.preset}?bg=${encodeURIComponent(radio.value)}`
      }
    })
  }
})()
