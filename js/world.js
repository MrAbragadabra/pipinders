'use strict';

(() => {
  const terrain = document.querySelector('.terrain');
  const label = document.getElementById('world-time-label');
  const season = document.documentElement.dataset.theme === 'winter' ? 'winter' : 'overworld';
  const captions = { day: 'ДЕНЬ', dusk: 'ВЕЧЕР', night: 'НОЧЬ', dawn: 'РАССВЕТ' };
  const moscowClock = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Europe/Moscow', hour: '2-digit', hourCycle: 'h23'
  });

  // Keep the last complete painting until the next one has decoded.
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let pending;
  function paint(phase) {
    if (pending?.dataset.phase === phase) return;
    const previous = terrain.querySelector('img:last-of-type');
    pending = null;
    if (previous?.dataset.phase === phase) return;
    const frame = new Image();
    frame.alt = '';
    frame.dataset.phase = phase;
    frame.fetchPriority = 'high';
    pending = frame;
    frame.onload = () => {
      if (pending !== frame) return;
      pending = null;
      terrain.classList.remove('fallback');
      terrain.insertBefore(frame, terrain.querySelector('.cabin'));
      terrain.dispatchEvent(new CustomEvent('landscape', { detail: frame }));
      if (!previous) return;
      if (reduced.matches || !frame.animate) {
        previous.remove();
        return;
      }
      const transition = [{ opacity: 0 }, { opacity: 1 }];
      const fade = frame.animate(transition, 1600);
      terrain.querySelector('.weather')?.animate(transition, 1600);
      fade.onfinish = fade.oncancel = () => previous.remove();
    };
    frame.onerror = () => {
      if (pending !== frame) return;
      pending = null;
      if (!previous) terrain.classList.add('fallback');
    };
    frame.src = '/assets/images/themes/' + season + '/' + phase + '.webp';
  }

  function updateWorldTime() {
    const hour = Number(moscowClock.format(new Date()));
    const phase = hour >= 20 || hour < 6 ? 'night'
      : hour < 8 ? 'dawn' : hour < 17 ? 'day' : 'dusk';
    document.body.dataset.dayphase = phase;
    if (label) label.textContent = 'МСК / ' + captions[phase];
    if (terrain) paint(phase);
  }

  let timer;
  function syncClock() {
    clearInterval(timer);
    if (!document.hidden) {
      updateWorldTime();
      timer = setInterval(updateWorldTime, 60_000);
    }
  }
  syncClock();
  document.addEventListener('visibilitychange', syncClock);
  window.addEventListener('pageshow', syncClock);

  const fox = document.querySelector('.fox');
  if (!fox) return;
  function resetFox(event) {
    if (event.animationName === 'fox-trip') fox.classList.remove('running');
  }
  fox.addEventListener('animationend', resetFox);
  fox.addEventListener('animationcancel', resetFox);
  fox.addEventListener('click', () => {
    if (reduced.matches) fox.classList.toggle('turned');
    else fox.classList.add('running');
  });
})();
