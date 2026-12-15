// Review queue and content lists: keyboard shortcuts and "select all". Works without JS (every action is a plain form).
(function () {
  var all = document.querySelector('[data-select-all]');
  if (all) all.addEventListener('change', function () {
    document.querySelectorAll('#bulk input[name="ids[]"]').forEach(function (c) { c.checked = all.checked; });
  });
  var items = Array.prototype.slice.call(document.querySelectorAll('.qitem'));
  if (!items.length) return;
  function current() { return items.indexOf(document.activeElement.closest('.qitem')); }
  document.addEventListener('keydown', function (e) {
    var t = e.target;
    if (e.ctrlKey || e.metaKey || e.altKey || /INPUT|TEXTAREA|SELECT/.test(t.tagName)) return;
    var i = current();
    if (e.key === 'j') { (items[i + 1] || items[0]).focus(); e.preventDefault(); }
    else if (e.key === 'k') { (items[i - 1] || items[items.length - 1]).focus(); e.preventDefault(); }
    else if (i >= 0 && (e.key === 'h' || e.key === 'd')) {
      var b = items[i].querySelector('[data-act="' + (e.key === 'h' ? 'hide' : 'dismiss') + '"]');
      if (b) b.click();
    } else if (i >= 0 && e.key === 'o') { var a = items[i].querySelector('[data-open]'); if (a) a.click(); }
  });
})();
