// Copies the solution from every <kelid-captcha> into the hidden kelid_token field of its form.
for (const el of document.querySelectorAll('kelid-captcha')) {
  const field = el.closest('form')?.querySelector('input[name="kelid_token"]')
  el.addEventListener('kelid-solved', (ev) => { if (field) field.value = typeof ev.detail === 'string' ? ev.detail : JSON.stringify(ev.detail) })
  el.addEventListener('kelid-expired', () => { if (field) field.value = '' })
}
