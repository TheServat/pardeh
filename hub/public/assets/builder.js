// Roadmap editor and category tree: drag and drop with keyboard-accessible buttons, YouTube lookup, subtitle picker.
// Every change is sent with the roadmap version it was based on; a 409 means someone else saved first.
(() => {
  const live = document.getElementById('live');
  const say = (t) => { if (live) live.textContent = t; };
  const el = (tag, attrs = {}, ...kids) => { const n = document.createElement(tag); Object.entries(attrs).forEach(([k, v]) => (k === 'text' ? (n.textContent = v) : n.setAttribute(k, v))); kids.forEach((k) => n.append(k)); return n; };

  // ---- roadmap builder ----
  const b = document.getElementById('builder');
  if (b) {
    let version = Number(b.dataset.version);
    let chain = Promise.resolve();   // requests run one after another so each carries the version the previous one produced
    const setVersion = (v) => { version = v; document.querySelectorAll('[data-v]').forEach((i) => { i.value = v; }); };
    const post = (action, body) => (chain = chain.then(async () => {
      const r = await fetch(`${b.dataset.base}/${b.dataset.id}/${action}`, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRF-TOKEN': b.dataset.csrf }, body: JSON.stringify({ v: version, ...body }) });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.version) { setVersion(d.version); say(b.dataset.msgMoved); return true; }
      say(r.status === 409 ? b.dataset.msgConflict : (d.detail || 'Error'));
      if (r.status === 409) alert(b.dataset.msgConflict);
      return false;
    }));

    const commit = () => {
      const secs = document.getElementById('sections');
      post('reorder-sections', { ids: [...secs.querySelectorAll(':scope > li.bsec')].map((li) => Number(li.dataset.id)) }).then(() => {
        const map = {}; secs.querySelectorAll('.bsteps').forEach((ol) => { map[ol.dataset.section] = [...ol.querySelectorAll(':scope > li.bstep')].map((li) => Number(li.dataset.id)); });
        return post('reorder-steps', { map });
      });
    };
    wireDnD(b, { itemSel: 'li.bsec, li.bstep', containerSel: '#sections, .bsteps', same: (a, c) => a.matches('li.bsec') === c.matches('#sections') || (a.matches('li.bstep') && c.matches('.bsteps')), onDrop: commit });
    b.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-move]'); if (!btn) return;
      const li = btn.closest('li.bstep, li.bsec'); const sib = btn.dataset.move === 'up' ? li.previousElementSibling : li.nextElementSibling;
      if (!sib) return;
      if (btn.dataset.move === 'up') li.before(sib); else li.after(sib);
      btn.focus(); say(`${li.querySelector('b, input')?.value || li.querySelector('b')?.textContent || ''}: ${[...li.parentElement.children].indexOf(li) + 1}/${li.parentElement.children.length}`); commit();
    });

    // YouTube lookup preview in the add-lesson row
    document.querySelectorAll('form.addstep').forEach((f) => {
      const input = f.querySelector('input[name=link]'); const out = f.querySelector('.lookup-out'); let t = 0, ctl = null, seq = 0;
      input.addEventListener('input', () => { clearTimeout(t); t = setTimeout(async () => {
        if (!input.value.trim()) { out.textContent = ''; return; }
        ctl?.abort(); ctl = new AbortController(); const mine = ++seq;
        try { const r = await fetch(`${f.dataset.lookup}?link=${encodeURIComponent(input.value.trim())}`, { signal: ctl.signal, headers: { Accept: 'application/json' } }); const d = await r.json(); if (mine !== seq) return;
          out.textContent = r.ok ? `${d.title || d.youtube_id} · EN ${d.revisions.en.length} · FA ${d.revisions.fa.length}` : (d.detail || ''); } catch { /* ignore */ }
      }, 400); });
    });

    // subtitle picker, loaded when a lesson editor opens
    document.querySelectorAll('details.bstep-edit').forEach((d) => d.addEventListener('toggle', async () => {
      const box = d.querySelector('.subpick'); if (!d.open || !box || box.dataset.loaded || !box.dataset.video) return; box.dataset.loaded = '1';
      const body = box.querySelector('.pick-body'); const res = await fetch(box.dataset.choices, { credentials: 'same-origin', headers: { Accept: 'application/json' } }); if (!res.ok) return; const data = await res.json(); body.replaceChildren();
      for (const lang of ['en', 'fa']) {
        const hidden = box.querySelector(`input[name=rev_${lang}_id]`); const group = el('fieldset', {}, el('legend', { text: lang === 'en' ? 'English' : 'فارسی' }));
        const choose = (id) => { hidden.value = id ?? ''; };
        const none = el('label', { class: 'rev' }, el('input', { type: 'radio', name: `pick_${d.dataset.step}_${lang}`, value: '' }), el('span', { text: '—' })); none.querySelector('input').checked = !data.chosen[lang]; none.querySelector('input').addEventListener('change', () => choose(null)); group.append(none);
        (data.revisions[lang] || []).forEach((rev) => {
          const radio = el('input', { type: 'radio', name: `pick_${d.dataset.step}_${lang}`, value: rev.id }); radio.checked = Number(data.chosen[lang]) === rev.id; radio.addEventListener('change', () => choose(rev.id));
          const cues = el('div', { class: 'cues', hidden: '' }); const prev = el('button', { type: 'button', class: 'chip tiny', text: '▶' });
          prev.addEventListener('click', async () => { if (!cues.hidden) { cues.hidden = true; return; } cues.hidden = false; if (cues.dataset.done) return; cues.dataset.done = '1';
            const c = await (await fetch(`${b.dataset.base}/cues/${rev.id}?video=${data.video_id}`, { credentials: 'same-origin', headers: { Accept: 'application/json' } })).json();
            (c.cues || []).forEach((x) => cues.append(el('div', {}, el('b', { text: x.start }), el('span', { text: x.text })))); });
          group.append(el('label', { class: 'rev' }, radio, el('span', { text: `#${rev.id} · ${rev.author || '—'} · ★ ${rev.stars}${rev.is_default ? ' · default' : ''}` }), prev, cues));
        });
        body.append(group);
      }
    }));
  }

  // ---- category tree ----
  const tree = document.getElementById('cattree');
  if (tree) {
    let token = tree.dataset.token; let chain = Promise.resolve();
    const save = () => (chain = chain.then(async () => {
      const items = []; const walk = (ol, parent) => ol.querySelectorAll(':scope > li.cnode').forEach((li) => { items.push({ id: Number(li.dataset.id), parent_id: parent }); walk(li.querySelector(':scope > ol.ctree'), Number(li.dataset.id)); });
      walk(tree.querySelector('ol.ctree'), null);
      const r = await fetch(tree.dataset.save, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRF-TOKEN': tree.dataset.csrf }, body: JSON.stringify({ token, items }) });
      const d = await r.json().catch(() => ({})); if (r.ok) { token = d.token; say('OK'); } else { say(d.detail || 'Error'); alert(d.detail || 'Error'); location.reload(); }
    }));
    wireDnD(tree, { itemSel: 'li.cnode', containerSel: 'ol.ctree', same: () => true, onDrop: save, noDescendantDrop: true });
    tree.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-cmove]'); if (!btn) return; const li = btn.closest('li.cnode'); const kind = btn.dataset.cmove;
      if (kind === 'up' && li.previousElementSibling) li.before(li.previousElementSibling);
      else if (kind === 'down' && li.nextElementSibling) li.after(li.nextElementSibling);
      else if (kind === 'in' && li.previousElementSibling) li.previousElementSibling.querySelector(':scope > ol.ctree').append(li);
      else if (kind === 'out') { const parentLi = li.parentElement.closest('li.cnode'); if (!parentLi) return; parentLi.after(li); }
      else return;
      btn.focus(); say(li.querySelector('b')?.textContent || ''); save();
    });
  }

  // Minimal HTML5 drag and drop: moves the dragged item before/after the hovered one, or into an empty container.
  function wireDnD(scope, { itemSel, containerSel, same, onDrop, noDescendantDrop }) {
    let drag = null;
    scope.addEventListener('dragstart', (e) => { const li = e.target.closest?.(itemSel); if (!li) return; drag = li; e.stopPropagation(); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', li.dataset.id || ''); requestAnimationFrame(() => li.classList.add('dragging')); });
    scope.addEventListener('dragover', (e) => {
      if (!drag) return; const over = e.target.closest?.(itemSel); const box = e.target.closest?.(containerSel);
      if (over && over !== drag && same(drag, over) && !(noDescendantDrop && drag.contains(over))) {
        e.preventDefault(); const r = over.getBoundingClientRect(); const after = e.clientY > r.top + r.height / 2;
        scope.querySelectorAll('.dropbefore, .dropafter').forEach((n) => n.classList.remove('dropbefore', 'dropafter')); over.classList.add(after ? 'dropafter' : 'dropbefore'); over._after = after;
      } else if (box && !over && same(drag, box)) { e.preventDefault(); box._empty = true; }
    });
    scope.addEventListener('drop', (e) => {
      if (!drag) return; const over = e.target.closest?.(itemSel); const box = e.target.closest?.(containerSel);
      if (over && over !== drag && same(drag, over) && !(noDescendantDrop && drag.contains(over))) { e.preventDefault(); over._after ? over.after(drag) : over.before(drag); }
      else if (box && same(drag, box) && !box.contains(drag) && !(noDescendantDrop && drag.contains(box))) { e.preventDefault(); box.append(drag); }
      else return; onDrop();
    });
    scope.addEventListener('dragend', () => { drag?.classList.remove('dragging'); scope.querySelectorAll('.dropbefore, .dropafter').forEach((n) => n.classList.remove('dropbefore', 'dropafter')); drag = null; });
  }
})();
