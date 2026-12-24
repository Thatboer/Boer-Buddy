(() => {
  'use strict';
  const host = document.getElementById('tutorial-player-host');
  const play = document.getElementById('tutorial-play');
  if (!host || !play) return;
  const chapters = [...document.querySelectorAll('.tutorial-chapter')];
  const status = document.querySelector('.tutorial-chapter-status');
  function update(time) {
    const active = chapters.filter(b => Number(b.dataset.seek) <= time + .05).pop();
    for (const b of chapters) {
      if (b === active) b.setAttribute('aria-current','true');
      else b.removeAttribute('aria-current');
    }
  }
  function load(time) {
    const iframe = document.createElement('iframe');
    iframe.title = 'BOER Buddy complete tutorial';
    iframe.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
    iframe.referrerPolicy = 'strict-origin-when-cross-origin';
    const params = new URLSearchParams({autoplay:'1',playsinline:'1',rel:'0',start:String(Math.max(0,Math.floor(time)))});
    iframe.src = 'https://www.youtube-nocookie.com/embed/e5G19W1D28M?' + params;
    host.replaceChildren(iframe);
    update(time);
  }
  play.addEventListener('click', event => {
    event.preventDefault();
    load(0);
    status.textContent = 'Now playing: Get started';
  });
  for (const chapter of chapters) {
    chapter.addEventListener('click', () => {
      load(Number(chapter.dataset.seek));
      status.textContent = 'Selected chapter: ' + chapter.querySelector('span').textContent;
    });
  }
  update(0);
})();
