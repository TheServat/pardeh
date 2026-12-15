// Progressive enhancement for the community pages. Everything also works without JavaScript.
(function () {
  // Copy link buttons.
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-copy]');
    if (!b) return;
    var done = function () { var old = b.textContent; b.textContent = b.dataset.done || 'OK'; setTimeout(function () { b.textContent = old; }, 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(b.dataset.copy).then(done, done); else done();
  });

  // Like, save and follow without leaving the page; on any failure the normal form post still happens.
  document.addEventListener('submit', function (e) {
    var f = e.target.closest('form[data-ajax]');
    if (!f || !window.fetch) return;
    e.preventDefault();
    var btn = f.querySelector('button'); if (btn) btn.disabled = true;
    fetch(f.action, { method: 'POST', body: new FormData(f), headers: { 'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest' }, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) {
        var on = !!d.on, hidden = f.querySelector('input[name=on]');
        if (hidden) hidden.value = on ? 0 : 1;
        if (btn) { btn.disabled = false; btn.setAttribute('aria-pressed', on ? 'true' : 'false'); btn.classList.toggle('on', on); }
        var c = f.querySelector('[data-count]'); if (c && d.count !== undefined) c.textContent = d.count;
        var icon = btn && btn.querySelector('span[aria-hidden]');
        if (icon) { var kind = f.querySelector('input[name=kind]'); icon.textContent = kind && kind.value === 'save' ? (on ? '★' : '☆') : (on ? '♥' : '♡'); }
        if (btn && btn.classList.contains('btn')) btn.classList.toggle('ghost', on);
      })
      .catch(function () { f.removeAttribute('data-ajax'); f.submit(); });
  });

  // Infinite scroll: the "show more" link stays as the fallback and the keyboard path.
  var more = document.querySelector('a[data-more]'), feed = document.getElementById('feed');
  if (more && feed && 'IntersectionObserver' in window) {
    var busy = false;
    var io = new IntersectionObserver(function (entries) {
      if (!entries[0].isIntersecting || busy) return;
      busy = true;
      var url = new URL(more.href); url.searchParams.set('partial', '1');
      fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
        .then(function (html) {
          if (!html.trim()) { more.remove(); io.disconnect(); return; }
          feed.insertAdjacentHTML('beforeend', html);
          var next = new URL(more.href); next.searchParams.set('page', String(parseInt(next.searchParams.get('page') || '2', 10) + 1)); more.href = next.toString();
          busy = false;
        })
        .catch(function () { io.disconnect(); });
    }, { rootMargin: '600px' });
    io.observe(more);
  }
})();
