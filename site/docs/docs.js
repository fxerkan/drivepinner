/* DrivePinner docs: theme, language switch, sidebar drawer, table of contents, copy, lightbox, search. */
(function () {
  'use strict';
  var d = document, root = d.documentElement;
  var lang = root.lang === 'tr' ? 'tr' : 'en';
  var T = {
    en: { themeDark: 'Switch to dark theme', themeLight: 'Switch to light theme', copy: 'Copy', copied: 'Copied',
      none: 'No results for “{q}”.', count: '{n} results', one: '1 result', hint: 'Type to search · ↑ ↓ to move · Enter to open', of: 'of', err: 'Search is not available right now.' },
    tr: { themeDark: 'Koyu temaya geç', themeLight: 'Açık temaya geç', copy: 'Kopyala', copied: 'Kopyalandı',
      none: '“{q}” için sonuç yok.', count: '{n} sonuç', one: '1 sonuç', hint: 'Aramak için yazın · ↑ ↓ ile gezinin · Enter ile açın', of: '/', err: 'Arama şu anda kullanılamıyor.' }
  }[lang];
  function $(id) { return d.getElementById(id); }
  var isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
  d.querySelectorAll('.sb-kbd').forEach(function (k) { k.textContent = isMac ? '⌘K' : 'Ctrl K'; });

  /* ------------------------------------------------------------ theme */
  var themeBtn = $('themeBtn');
  function syncTheme() { themeBtn.setAttribute('aria-label', root.dataset.theme === 'dark' ? T.themeLight : T.themeDark); }
  themeBtn.addEventListener('click', function () {
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('dp-theme', root.dataset.theme); } catch (e) {}
    syncTheme();
  });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) {
    var saved = null; try { saved = localStorage.getItem('dp-theme'); } catch (x) {}
    if (!saved) { root.dataset.theme = e.matches ? 'dark' : 'light'; syncTheme(); }
  });
  syncTheme();

  /* ------------------------------------------------------------ language switch keeps the anchor */
  d.querySelectorAll('.lang a').forEach(function (a) {
    a.addEventListener('click', function () {
      try { localStorage.setItem('dp-lang', a.dataset.lang); } catch (e) {}
      if (location.hash) a.href = a.href.split('#')[0] + location.hash;
    });
  });

  /* ------------------------------------------------------------ header shadow */
  var top = $('top');
  function onScroll() { top.classList.toggle('scrolled', scrollY > 4); }
  addEventListener('scroll', onScroll, { passive: true }); onScroll();

  /* ------------------------------------------------------------ sidebar drawer (mobile) */
  var side = $('sidebar'), sideBtn = $('sideBtn'), backdrop = $('sideBackdrop'), main = $('content');
  var drawerMq = matchMedia('(max-width: 1000px)');
  function setDrawer(open) {
    side.classList.toggle('open', open);
    sideBtn.setAttribute('aria-expanded', String(open));
    backdrop.hidden = !open;
    [main, top, d.querySelector('.toc')].forEach(function (el) { if (el) { if (open) el.setAttribute('inert', ''); else el.removeAttribute('inert'); } });
    d.body.style.overflow = open ? 'hidden' : '';
    if (open) { var cur = side.querySelector('[aria-current=page]') || side.querySelector('a'); (cur || side).focus(); }
  }
  function updateDrawerRole() {
    if (drawerMq.matches) { side.setAttribute('role', 'dialog'); side.setAttribute('aria-modal', 'true'); }
    else { side.removeAttribute('role'); side.removeAttribute('aria-modal'); if (side.classList.contains('open')) setDrawer(false); }
  }
  drawerMq.addEventListener('change', updateDrawerRole); updateDrawerRole();
  sideBtn.addEventListener('click', function () { setDrawer(true); });
  $('sideClose').addEventListener('click', function () { setDrawer(false); sideBtn.focus(); });
  backdrop.addEventListener('click', function () { setDrawer(false); sideBtn.focus(); });
  side.addEventListener('keydown', function (e) {
    if (!side.classList.contains('open')) return;
    if (e.key === 'Escape') { setDrawer(false); sideBtn.focus(); }
    if (e.key === 'Tab') {
      var f = side.querySelectorAll('a,button'); var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && d.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && d.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });

  /* ------------------------------------------------------------ table of contents scrollspy */
  var tocLinks = Array.prototype.slice.call(d.querySelectorAll('.toc a'));
  if (tocLinks.length && 'IntersectionObserver' in window) {
    var heads = tocLinks.map(function (a) { return $(decodeURIComponent(a.hash.slice(1))); }).filter(Boolean);
    var visible = {};
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { visible[en.target.id] = en.isIntersecting; });
      var active = null;
      for (var i = 0; i < heads.length; i++) { if (visible[heads[i].id]) { active = heads[i].id; break; } }
      if (!active) {  // between headings: the last one above the viewport
        for (var j = heads.length - 1; j >= 0; j--) { if (heads[j].getBoundingClientRect().top < 120) { active = heads[j].id; break; } }
      }
      tocLinks.forEach(function (a) {
        var on = a.hash.slice(1) === active; a.classList.toggle('active', on);
        if (on) a.setAttribute('aria-current', 'location'); else a.removeAttribute('aria-current');
      });
    }, { rootMargin: '-70px 0px -60% 0px' });
    heads.forEach(function (h) { io.observe(h); });
  }

  /* ------------------------------------------------------------ copy buttons */
  d.querySelectorAll('.copy').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var text = btn.parentNode.querySelector('code').textContent, lab = btn.querySelector('span');
      function done() {
        lab.textContent = T.copied; btn.classList.add('done');
        setTimeout(function () { lab.textContent = T.copy; btn.classList.remove('done'); }, 1800);
      }
      function fallback() {
        var ta = d.createElement('textarea'); ta.value = text; ta.setAttribute('readonly', '');
        ta.style.position = 'fixed'; ta.style.opacity = '0'; d.body.appendChild(ta); ta.select();
        try { d.execCommand('copy'); done(); } catch (e) {} d.body.removeChild(ta);
      }
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done, fallback); else fallback();
    });
  });

  /* ------------------------------------------------------------ lightbox */
  var lb = $('lightbox'), shots = Array.prototype.slice.call(d.querySelectorAll('.prose a.zoom')), cur = 0, opener = null;
  function show(i) {
    cur = (i + shots.length) % shots.length;
    var a = shots[cur], img = a.querySelector('img');
    $('lbImg').src = a.getAttribute('href'); $('lbImg').alt = img.alt;
    $('lbCap').innerHTML = '';
    $('lbCap').appendChild(d.createTextNode(img.alt));
    if (shots.length > 1) { var c = d.createElement('span'); c.className = 'lb-count'; c.textContent = (cur + 1) + ' ' + T.of + ' ' + shots.length; $('lbCap').appendChild(c); }
  }
  if (lb && lb.showModal) {
    var multi = shots.length > 1;
    $('lbPrev').hidden = $('lbNext').hidden = !multi;
    shots.forEach(function (a, i) {
      a.addEventListener('click', function (e) { e.preventDefault(); opener = a; show(i); lb.showModal(); $('lbClose').focus(); });
    });
    $('lbPrev').addEventListener('click', function () { show(cur - 1); });
    $('lbNext').addEventListener('click', function () { show(cur + 1); });
    $('lbClose').addEventListener('click', function () { lb.close(); });
    lb.addEventListener('click', function (e) { if (e.target === lb || e.target.tagName === 'FIGURE') lb.close(); });
    lb.addEventListener('close', function () { if (opener) opener.focus(); });
    lb.addEventListener('keydown', function (e) {
      if (!multi) return;
      if (e.key === 'ArrowRight') show(cur + 1); else if (e.key === 'ArrowLeft') show(cur - 1);
    });
    var sx = null;
    lb.addEventListener('touchstart', function (e) { sx = e.touches[0].clientX; }, { passive: true });
    lb.addEventListener('touchend', function (e) { if (sx === null || !multi) return; var dx = e.changedTouches[0].clientX - sx; if (Math.abs(dx) > 50) show(cur + (dx < 0 ? 1 : -1)); sx = null; });
  }

  /* ------------------------------------------------------------ search */
  var dlg = $('searchDlg'), input = $('searchInput'), list = $('searchList'), status = $('searchStatus');
  var data = null, loading = null, results = [], sel = -1, lastFocus = null;
  function norm(s) {
    return (s || '').toLocaleLowerCase(lang === 'tr' ? 'tr' : 'en').replace(/ı/g, 'i').normalize('NFD').replace(/[̀-ͯ]/g, '');
  }
  function load() {
    if (loading) return loading;
    loading = fetch('../search.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (j) {
      data = (j[lang] || []).map(function (s) { return { s: s, t: norm(s.t), h: norm(s.h), x: norm(s.x) }; });
    });
    loading.catch(function () { status.textContent = T.err; loading = null; });
    return loading;
  }
  function esc(s) { return s.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function highlight(text, terms) {
    // the normalized text keeps the same length per character for Latin + Turkish letters, so offsets map back
    var n = norm(text), marks = [];
    terms.forEach(function (t) { var i = n.indexOf(t); while (i > -1 && marks.length < 12) { marks.push([i, i + t.length]); i = n.indexOf(t, i + t.length); } });
    if (n.length !== text.length) return esc(text);
    marks.sort(function (a, b) { return a[0] - b[0]; });
    var out = '', pos = 0;
    marks.forEach(function (m) { if (m[0] < pos) return; out += esc(text.slice(pos, m[0])) + '<mark>' + esc(text.slice(m[0], m[1])) + '</mark>'; pos = m[1]; });
    return out + esc(text.slice(pos));
  }
  function snippet(text, terms) {
    var n = norm(text), at = -1;
    terms.forEach(function (t) { var i = n.indexOf(t); if (i > -1 && (at < 0 || i < at)) at = i; });
    if (at < 0) return text.slice(0, 160);
    var start = Math.max(0, at - 50), end = Math.min(text.length, start + 170);
    return (start > 0 ? '…' : '') + text.slice(start, end) + (end < text.length ? '…' : '');
  }
  function run() {
    var q = input.value.trim(), terms = norm(q).split(/\s+/).filter(Boolean);
    results = []; sel = -1;
    if (!terms.length || !data) { render(q); return; }
    data.forEach(function (e) {
      var score = 0;
      for (var i = 0; i < terms.length; i++) {
        var t = terms[i], s = 0;
        if (e.h.indexOf(t) > -1) s += 10;
        if (e.t.indexOf(t) > -1) s += 6;
        if (e.x.indexOf(t) > -1) s += 1 + Math.min(3, e.x.split(t).length - 2);
        if (!s) return;
        score += s;
      }
      if (!e.s.a) score += 2;
      results.push({ e: e.s, score: score });
    });
    results.sort(function (a, b) { return b.score - a.score; });
    results = results.slice(0, 20);
    render(q, terms);
  }
  function render(q, terms) {
    list.innerHTML = '';
    results.forEach(function (r, i) {
      var e = r.e, li = d.createElement('li');
      li.id = 'sr' + i; li.setAttribute('role', 'option'); li.setAttribute('aria-selected', 'false');
      var href = e.p + '.html' + (e.a ? '#' + e.a : '');
      li.innerHTML = '<a href="' + href + '" tabindex="-1"><span class="sr-page">' + esc(e.t) + '</span>' +
        '<span class="sr-title">' + highlight(e.h || e.t, terms) + '</span>' +
        '<span class="sr-snip">' + highlight(snippet(e.x, terms), terms) + '</span></a>';
      li.addEventListener('mousemove', function () { select(i); });
      li.querySelector('a').addEventListener('click', function () { dlg.close(); });
      list.appendChild(li);
    });
    input.setAttribute('aria-expanded', String(results.length > 0));
    if (!q) status.textContent = T.hint;
    else if (!results.length) status.textContent = data ? T.none.replace('{q}', q) : '';
    else status.textContent = results.length === 1 ? T.one : T.count.replace('{n}', results.length);
    if (results.length) select(0);
    else input.removeAttribute('aria-activedescendant');
  }
  function select(i) {
    var items = list.children; if (!items.length) return;
    if (sel > -1 && items[sel]) items[sel].setAttribute('aria-selected', 'false');
    sel = (i + items.length) % items.length;
    items[sel].setAttribute('aria-selected', 'true');
    input.setAttribute('aria-activedescendant', items[sel].id);
    items[sel].scrollIntoView({ block: 'nearest' });
  }
  function openSearch() {
    if (dlg.open) { input.select(); return; }
    lastFocus = d.activeElement;
    dlg.showModal(); input.focus(); input.select();
    if (!data) load().then(run); else run();
  }
  $('searchBtn').addEventListener('click', openSearch);
  $('searchClose').addEventListener('click', function () { dlg.close(); });
  dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener('close', function () { if (lastFocus && lastFocus.focus) lastFocus.focus(); });
  input.addEventListener('input', run);
  input.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { e.preventDefault(); dlg.close(); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); select(sel + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); select(sel - 1); }
    else if (e.key === 'Enter' && sel > -1 && list.children[sel]) {
      e.preventDefault(); var a = list.children[sel].querySelector('a'); dlg.close(); location.href = a.href;
    }
  });
  d.addEventListener('keydown', function (e) {
    var tag = (e.target.tagName || '').toLowerCase(), typing = tag === 'input' || tag === 'textarea' || e.target.isContentEditable;
    if ((e.key === 'k' || e.key === 'K') && (e.metaKey || e.ctrlKey)) { e.preventDefault(); openSearch(); }
    else if (e.key === '/' && !typing && !e.metaKey && !e.ctrlKey && !e.altKey) { e.preventDefault(); openSearch(); }
  });
  // close the search dialog when following a result to an anchor on the same page
  addEventListener('hashchange', function () { if (dlg.open) dlg.close(); });
})();
