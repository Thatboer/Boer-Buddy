(() => {
  'use strict';
  const player = document.getElementById('buddy-walkthrough');
  if (!player) return;
  const chapters = [...document.querySelectorAll('.tutorial-chapter')];
  const status = document.querySelector('.tutorial-chapter-status');
  let pending = null;
  function update() {
    const active = chapters.filter(b => Number(b.dataset.seek) <= player.currentTime + 0.05).pop();
    for (const b of chapters) {
      if (b === active) b.setAttribute('aria-current','true');
      else b.removeAttribute('aria-current');
    }
  }
  function seek(button) {
    const time = Number(button.dataset.seek);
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
  for (const button of chapters) button.addEventListener('click', () => seek(button));
  player.addEventListener('loadedmetadata', () => { if (pending) seek(pending); });
  player.addEventListener('timeupdate', update);
  player.addEventListener('seeked', update);
  player.addEventListener('error', () => {
    pending = null;
    status.textContent = 'Video could not load. Use the download link below.';
  });
  update();
})();
