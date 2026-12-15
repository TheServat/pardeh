// Learning roadmaps (public pages). Progressive enhancement: the pages work without it; it adds copy buttons, search
// suggestions and, for signed-in visitors, progress rings, step checks and the "For you" tab.
(() => {
  const root = document.querySelector('.learn');
  const lang = root?.dataset.lang || document.documentElement.lang || 'fa';
  const base = root?.dataset.base || '';
  const fa = lang === 'fa';
  const digits = (s) => (fa ? String(s).replace(/\d/g, (d) => '۰۱۲۳۴۵۶۷۸۹'[d]) : String(s));

  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-copy]');
    if (!b) return;
    try { await navigator.clipboard.writeText(b.dataset.copy); } catch { return; }
    const label = b.querySelector('span');
    const old = label?.textContent;
    if (label) { label.textContent = b.dataset.done; setTimeout(() => { label.textContent = old; }, 1600); } else { b.setAttribute('aria-label', b.dataset.done); }
  });

  // ---- suggestions: debounced, stale responses ignored, aborted on new input ----
  const form = document.querySelector('.lsearch');
  if (form) {
    const input = form.querySelector('input[type=search]');
    const list = form.querySelector('.sug');
    let timer = 0, ctl = null, seq = 0;
    const close = () => { list.hidden = true; input.setAttribute('aria-expanded', 'false'); };
    input.addEventListener('input', () => {
      clearTimeout(timer);
      const q = input.value.trim();
      if (q.length < 2) { close(); return; }
      timer = setTimeout(async () => {
        ctl?.abort(); ctl = new AbortController(); const mine = ++seq;
        try {
          const r = await fetch(`${form.dataset.suggest}?q=${encodeURIComponent(q)}`, { signal: ctl.signal, headers: { Accept: 'application/json' } });
          if (!r.ok || mine !== seq) return;
          const d = await r.json();
          if (mine !== seq) return;
          list.replaceChildren();
          const add = (href, text, note) => { const li = document.createElement('li'); li.setAttribute('role', 'option'); const a = document.createElement('a'); a.href = href; a.textContent = text; if (note) { const s = document.createElement('small'); s.textContent = note; a.append(s); } li.append(a); list.append(li); };
          (d.categories || []).forEach((c) => add(`${base}/learn/c/${c.slug}`, c.name, digits(c.count)));
          (d.roadmaps || []).forEach((c) => add(`${base}/learn/${c.slug}`, c.title, c.category || ''));
          if (d.suggestion) add(`${base}/learn?q=${encodeURIComponent(d.suggestion)}`, d.suggestion, '↵');
          list.hidden = list.children.length === 0; input.setAttribute('aria-expanded', String(!list.hidden));
        } catch { /* aborted or offline: keep the plain form */ }
      }, 200);
    });
    input.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); if (e.key === 'ArrowDown') list.querySelector('a')?.focus(); });
    list.addEventListener('keydown', (e) => {
      const links = [...list.querySelectorAll('a')]; const i = links.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); links[Math.min(i + 1, links.length - 1)]?.focus(); }
      if (e.key === 'ArrowUp') { e.preventDefault(); (i <= 0 ? input : links[i - 1]).focus(); }
      if (e.key === 'Escape') { close(); input.focus(); }
    });
    document.addEventListener('click', (e) => { if (!form.contains(e.target)) close(); });
  }

  // ---- personal state ----
  let csrf = '';
  const rings = () => [...document.querySelectorAll('[data-ring]')];
  const setRing = (el, s) => { const p = s.total ? Math.round((s.done / s.total) * 100) : 0; el.style.setProperty('--p', p); el.querySelector('b').textContent = digits(p) + (fa ? '٪' : '%'); el.hidden = s.done === 0; };
  const applyRings = (progress) => rings().forEach((el) => { const s = progress[el.dataset.ring]; if (s) setRing(el, s); });

  // ---- likes and saves (generic social module): the server states the end result, so a retry or double click is harmless ----
  const paintMarks = (marks) => document.querySelectorAll('[data-social]').forEach((bar) => {
    const mine = marks[bar.dataset.id] || [];
    bar.querySelectorAll('[data-mark]').forEach((b) => setMark(b, mine.includes(b.dataset.mark)));
  });
  const setMark = (b, on) => { b.setAttribute('aria-pressed', String(on)); b.classList.toggle('on', on); const i = b.querySelector('[data-icon]'); if (i) i.textContent = b.dataset.mark === 'like' ? (on ? '♥' : '♡') : (on ? '★' : '☆'); };
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-mark]'); if (!b || !csrf) return;   // not signed in: the link goes to the login page
    e.preventDefault();
    const bar = b.closest('[data-social]'); const want = b.getAttribute('aria-pressed') !== 'true'; const seq = (b._seq = (b._seq || 0) + 1);
    setMark(b, want);
    try {
      const r = await fetch('/community/mark', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRF-TOKEN': csrf }, body: JSON.stringify({ kind: b.dataset.mark, type: bar.dataset.type, id: Number(bar.dataset.id), on: want }) });
      if (!r.ok) throw new Error();
      const d = await r.json();
      if (seq === b._seq) { setMark(b, !!d.on); const c = b.querySelector('[data-count]'); if (c && d.count !== undefined) c.textContent = digits(d.count); }   // a late answer never overwrites a newer click
    } catch { if (seq === b._seq) setMark(b, !want); }
  });

  async function load() {
    const ids = [...new Set(rings().map((r) => r.dataset.ring))].slice(0, 60);
    const roadmap = root?.dataset.roadmap;
    if (!ids.length && !roadmap && !document.querySelector('[data-social]')) return;
    let d;
    try { d = await (await fetch(`/learn/me/state?ids=${ids.join(',')}${roadmap ? `&roadmap=${roadmap}` : ''}`, { credentials: 'same-origin', headers: { Accept: 'application/json' } })).json(); } catch { return; }
    if (!d.signed_in) return;
    csrf = d.csrf;
    paintMarks(d.marks || {});
    // Cacheable pages have no session: reveal the comment form with this visit's CSRF token.
    document.querySelectorAll('form[data-comment-form]').forEach((f) => { f.querySelector('input[name=_token]').value = csrf; f.hidden = false; });
    document.querySelectorAll('[data-signin]').forEach((e) => { e.hidden = true; });
    document.getElementById('tab-foryou')?.removeAttribute('hidden');
    applyRings(d.progress || {});
    if (roadmap) enableChecks(new Set((d.done || []).map(String)));
  }

  function enableChecks(done) {
    const total = document.querySelectorAll('li.step[data-step], .outline li[data-step]').length;
    const steps = [...new Set([...document.querySelectorAll('[data-step]')].map((e) => e.dataset.step))];
    const all = steps.filter((id) => document.querySelector(`li.step[data-step="${id}"], .outline li[data-step="${id}"]`));
    const paint = () => {
      document.querySelectorAll('.check, .done-btn').forEach((c) => { const on = done.has(c.dataset.step); c.hidden = false; c.setAttribute(c.classList.contains('check') ? 'aria-checked' : 'aria-pressed', String(on)); if (c.classList.contains('done-btn')) c.classList.toggle('ghost', !on); });
      document.querySelectorAll('li.step').forEach((li) => li.classList.toggle('done', done.has(li.dataset.step)));
      const n = all.filter((id) => done.has(id)).length; const t = all.length || total; const pct = t ? Math.round((n / t) * 100) : 0;
      document.querySelectorAll('.progress-line').forEach((p) => { p.hidden = false; p.querySelector('i').style.width = pct + '%'; p.querySelector('.pct').textContent = `${digits(n)} / ${digits(t)}`; });
      document.querySelectorAll('.ring.big').forEach((r) => setRing(r, { done: n, total: t }));
    };
    paint();
    document.addEventListener('click', async (e) => {
      const c = e.target.closest('.check, .done-btn'); if (!c) return;
      const id = c.dataset.step; const want = !done.has(id);
      want ? done.add(id) : done.delete(id); paint();   // optimistic; the server is idempotent and orders by timestamp
      try {
        const r = await fetch('/learn/me/progress', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRF-TOKEN': csrf }, body: JSON.stringify({ step_id: Number(id), done: want, ts: Date.now() }) });
        if (!r.ok) throw new Error();
      } catch { want ? done.delete(id) : done.add(id); paint(); }
    });
  }

  // ---- For you tab ----
  const fy = document.getElementById('tab-foryou');
  if (fy) fy.addEventListener('click', async () => {
    document.querySelectorAll('.tabs .tab').forEach((t) => t.setAttribute('aria-selected', String(t === fy)));
    const feed = document.getElementById('feed'); let seq = (fy._seq = (fy._seq || 0) + 1);
    try {
      const d = await (await fetch(`/learn/me/for-you?lang=${lang}`, { credentials: 'same-origin', headers: { Accept: 'application/json' } })).json();
      if (seq !== fy._seq) return; // a newer click won
      feed.innerHTML = d.html; // server-rendered, escaped Blade output
      const r = await (await fetch(`/learn/me/state?ids=${(d.ids || []).join(',')}`, { credentials: 'same-origin' })).json(); applyRings(r.progress || {});
    } catch { /* keep the current list */ }
  });

  load();
})();
