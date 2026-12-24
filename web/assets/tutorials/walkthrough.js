(() => {
  'use strict';
  const player = document.getElementById('buddy-walkthrough');
  if (!player) return;
  const chapters = [...document.querySelectorAll('.tutorial-chapter')];
  const status = document.querySelector('.tutorial-chapter-status');
  const music = document.getElementById('tutorial-music-mode');
  const silent = document.getElementById('tutorial-caption-mode');
  const host = document.getElementById('tutorial-youtube-player');
  const label = document.getElementById('tutorial-mode-label');
  let pending = null, mode = 'silent', selected = 0;
  function update(time = player.currentTime) {
    const active = chapters.filter(b => Number(b.dataset.seek) <= time + 0.05).pop();
    for (const b of chapters) {
      if (b === active) b.setAttribute('aria-current','true');
      else b.removeAttribute('aria-current');
    }
  }
  function loadMusic(time) {
    const iframe = document.createElement('iframe');
    iframe.title = 'BOER Buddy tutorial with soundtrack (YouTube)';
    iframe.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
    iframe.allowFullscreen = true;
    iframe.referrerPolicy = 'strict-origin-when-cross-origin';
    const params = new URLSearchParams({autoplay:'1',playsinline:'1',start:String(Math.max(0,Math.floor(time)))});
    iframe.src = 'https://www.youtube-nocookie.com/embed/e5G19W1D28M?' + params;
    host.replaceChildren(iframe);
  }
  function seek(button) {
    const time = Number(button.dataset.seek);
    selected = time;
    if (mode === 'music') {
      loadMusic(time);
      status.textContent = 'Selected chapter: ' + button.querySelector('span').textContent;
      update(time);
      return;
    }
    if (player.readyState < 1) {
      pending = button;
      status.textContent = 'Loading walkthrough…';
      player.load();
      return;
    }
    pending = null;
    player.currentTime = Math.min(time, player.duration);
    status.textContent = 'Selected chapter: ' + button.querySelector('span').textContent;
    update();
  }
  music.addEventListener('click', () => {
    if (mode === 'music') return;
    selected = player.currentTime || selected;
    player.pause(); player.hidden = true; host.hidden = false;
    mode = 'music'; pending = null;
    music.setAttribute('aria-pressed','true'); silent.setAttribute('aria-pressed','false');
    label.textContent = 'Captioned · Music via YouTube';
    status.textContent = 'Playing with music. Select any chapter to jump to it.';
    loadMusic(selected); update(selected);
  });
  silent.addEventListener('click', () => {
    if (mode === 'silent') return;
    mode = 'silent'; host.replaceChildren(); host.hidden = true; player.hidden = false;
    music.setAttribute('aria-pressed','false'); silent.setAttribute('aria-pressed','true');
    label.textContent = 'Captioned · No audio';
    const chapter = chapters.filter(b => Number(b.dataset.seek) <= selected + .05).pop();
    if (chapter) seek(chapter);
  });
  for (const button of chapters) button.addEventListener('click', () => seek(button));
  player.addEventListener('loadedmetadata', () => { if (mode === 'silent' && pending) seek(pending); });
  player.addEventListener('timeupdate', () => { if (mode === 'silent') update(); });
  player.addEventListener('seeked', () => { if (mode === 'silent') update(); });
  player.addEventListener('error', () => {
    pending = null;
    if (mode === 'silent') status.textContent = 'Video could not load. Use the download link below.';
  });
  update();
})();
