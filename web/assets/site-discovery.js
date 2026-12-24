(() => {
  'use strict';
  const script = document.currentScript;
  const base = new URL('../', script.src);
  const triggers = [...document.querySelectorAll('[data-guide-search]')];
  const dialog = document.createElement('dialog');
  if (typeof dialog.showModal !== 'function') return;
  dialog.id = 'guide-search-dialog';
  dialog.className = 'guide-search-dialog';
  dialog.setAttribute('aria-labelledby', 'guide-search-title');
  dialog.innerHTML = `
    <div class="search-shell">
      <div class="search-top"><div><span class="eyebrow">BOER BUDDY / HELP CENTER</span><h2 id="guide-search-title">Find your answer.</h2></div>
        <button class="search-close button secondary" type="button" aria-label="Close search"><svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg></button></div>
      <label class="search-field" for="guide-search-input"><svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/></svg><input id="guide-search-input" aria-label="Search documentation topics" type="search" placeholder="Search setup, voices, Spotify…" autocomplete="off" spellcheck="false"></label>
      <div class="search-meta"><span id="guide-search-status" role="status" aria-live="polite">Find a guide or topic</span><kbd>Esc</kbd></div>
      <div id="guide-search-results" class="search-results" aria-label="Search results"></div>
      <div class="search-footer"><span>Private, on-device search. No account needed.</span><a href="${new URL('#guide', base)}">Browse all guides</a></div>
    </div>`;
  document.body.append(dialog);
  const input = dialog.querySelector('input');
  const results = dialog.querySelector('#guide-search-results');
  const status = dialog.querySelector('#guide-search-status');
  const suggestions = [
    ['Install or update on Windows', 'guides/getting-started.html#section-download-and-try-it'],
    ['Set up your microphone', 'guides/pc-companion.html'],
    ['Connect Spotify', 'guides/integrations.html'],
    ['Explore natural voices', 'guides/local-voice.html'],
    ['Connect a CrowPanel', 'guides/usb.html'],
  ];
  let data, request, returnFocus, generation = 0;
  const normalize = str => str.normalize('NFKD').toLowerCase().replace(/[\u0300-\u036f]/g,'');
  const stop = new Set(['a','an','the','i','me','my','do','does','how','can','could','to','for','in','on','of','is','are','with','and','what','where','please','it','this','that']);
  const terms = q => {
    const all = normalize(q).match(/[a-z0-9]+/g) || [];
    const useful = all.filter(word => !stop.has(word));
    return useful.length ? useful : all;
  };
  const score = (entry, words, query) => {
    const title = normalize(entry.title), heading = normalize(entry.heading), body = normalize(entry.text);
    let points = 0;
    for (const word of words) {
      let weight = 0;
      if (heading.includes(word)) weight += 10;
      if (title.includes(word)) weight += 5;
      if (body.includes(word)) weight += Math.min(4, body.split(word).length - 1);
      if (!weight) return 0;
      points += weight;
    }
    if (heading.includes(query)) points += 12;
    if (title.includes(query)) points += 7;
    if (words.length > 1 && body.includes(query)) points += 3;
    return points;
  };
  function snippet(text, words) {
    if (!text) return '';
    const lower = normalize(text);
    const positions = words.map(word => lower.indexOf(word)).filter(n => n >= 0);
    const hit = positions.length ? Math.min(...positions) : 0;
    const start = Math.max(0, hit - 38), end = Math.min(text.length, start + 145);
    return (start ? '…' : '') + text.slice(start, end).trim() + (end < text.length ? '…' : '');
  }
  function row(title, subtitle, url, detail) {
    const link = document.createElement('a');
    link.className = 'search-result';
    link.href = new URL(url, base);
    const label = document.createElement('div');
    const h = document.createElement('strong'); h.textContent = title; label.append(h);
    const sub = document.createElement('small'); sub.textContent = subtitle; label.append(sub);
    if (detail) { const p = document.createElement('p'); p.textContent = detail; label.append(p); }
    const arrow = document.createElement('span'); arrow.className = 'search-arrow'; arrow.setAttribute('aria-hidden','true'); arrow.innerHTML = '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M5 12h14m-6-6 6 6-6 6"/></svg>';
    link.append(label, arrow);
    // Closing on same-page anchor navigation must not focus the search trigger.
    link.addEventListener('click', () => { returnFocus = null; dialog.close(); });
    return link;
  }
  function load() {
    if (data) return Promise.resolve(data);
    if (!request) request = fetch(new URL('assets/guide-search.json', base), {credentials:'same-origin'})
      .then(r => { if (!r.ok) throw Error('Guide index unavailable'); return r.json(); })
      .then(rows => { data = rows.filter(e => typeof e.url === 'string' && /^guides\/[a-z0-9-]+\.html(?:#[a-z0-9-]+)?$/.test(e.url)); return data; })
      .catch(error => { request = null; throw error; });
    return request;
  }
  async function render() {
    const version = ++generation;
    const q = input.value.trim(), words = terms(q).slice(0, 12);
    results.replaceChildren();
    if (!words.length) {
      status.textContent = 'Popular topics';
      for (const [title, url] of suggestions) results.append(row(title,'Documentation',url,''));
      return;
    }
    status.textContent = 'Searching guides…';
    try {
      const entries = await load();
      if (version !== generation || !dialog.open) return;
      const matches = entries.map(entry => ({entry, points:score(entry, words, words.join(' '))}))
        .filter(x => x.points > 0).sort((a,b) => b.points - a.points || a.entry.title.localeCompare(b.entry.title)).slice(0, 8);
      status.textContent = matches.length ? `${matches.length} best match${matches.length === 1 ? '' : 'es'}` : 'No matching topics';
      for (const {entry} of matches) results.append(row(entry.heading === 'Overview' ? entry.title : entry.heading, entry.heading === 'Overview' ? 'Documentation' : entry.title, entry.url, snippet(entry.text,words)));
      if (!matches.length) { const p = document.createElement('p'); p.className = 'search-empty'; p.textContent = 'Try a shorter term, such as microphone, USB, Spotify or installer.'; results.append(p); }
    } catch {
      if (version !== generation) return;
      status.textContent = 'Search is temporarily unavailable';
      const p = document.createElement('p'); p.className = 'search-empty'; p.textContent = 'You can still browse all the guides below.'; results.append(p);
    }
  }
  function open(trigger) {
    if (dialog.open) return;
    returnFocus = trigger || document.activeElement;
    dialog.showModal();
    input.value = '';
    render();
    input.focus();
    // Warm the local index only after a person chooses search.
    load().catch(() => {});
  }
  for (const t of triggers) { t.hidden = false; t.addEventListener('click', () => open(t)); }
  dialog.querySelector('.search-close').addEventListener('click', () => dialog.close());
  input.addEventListener('input', render);
  input.addEventListener('keydown', event => {
    if ((event.key === 'ArrowDown' || event.key === 'Enter') && results.querySelector('a')) {
      event.preventDefault(); const first = results.querySelector('a');
      if (event.key === 'Enter') first.click(); else first.focus();
    }
  });
  results.addEventListener('keydown', event => {
    if (!['ArrowDown','ArrowUp'].includes(event.key)) return;
    const links = [...results.querySelectorAll('a')], i = links.indexOf(document.activeElement);
    if (i < 0) return;
    event.preventDefault();
    if (event.key === 'ArrowUp' && i === 0) input.focus();
    else links[Math.max(0,Math.min(links.length-1,i+(event.key === 'ArrowDown'?1:-1)))].focus();
  });
  dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
  dialog.addEventListener('close', () => { generation++; if (returnFocus?.isConnected) returnFocus.focus({preventScroll:true}); returnFocus = null; });
  document.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k' && !event.altKey && !event.defaultPrevented && event.target?.tagName !== 'CANVAS') {
      event.preventDefault(); open();
    }
  });
  // Current section indicators on the main page and desktop guide table of contents.
  const links = [...document.querySelectorAll('.signature-page .topbar nav a[href^="#"], .doc-toc a[href^="#"], .mobile-toc a[href^="#"]')].map(link => ({link, target:document.getElementById(link.hash.slice(1))})).filter(x => x.target);
  if (links.length) {
    const sections = [...new Set(links.map(x=>x.target))].sort((a,b)=>a.compareDocumentPosition(b)&Node.DOCUMENT_POSITION_FOLLOWING?-1:1);
    let scheduled = false;
    const update = () => {
      scheduled = false;
      const marker = (document.querySelector('.topbar')?.offsetHeight || 70) + 40;
      const current = sections.filter(section => section.getBoundingClientRect().top <= marker).pop();
      for (const {link,target} of links) {
        if (target === current) link.setAttribute('aria-current','location'); else link.removeAttribute('aria-current');
      }
    };
    const schedule = () => { if (!scheduled) { scheduled = true; requestAnimationFrame(update); } };
    addEventListener('scroll',schedule,{passive:true}); addEventListener('resize',schedule,{passive:true}); update();
  }
})();
